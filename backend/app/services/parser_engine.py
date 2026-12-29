"""Multi-language AST Codebase Intelligence Engine using Tree-sitter + Python AST enrichment.

Supports Python, JavaScript, TypeScript/TSX, Java, Go, C++, C#, Rust, and PHP with an extensible
language registry. Extracts classes, functions, methods, signatures, imports, API endpoints,
database models, background workers, events, integrations, tests, entrypoints, design patterns,
and explicit vs. inferred relationships."""

from __future__ import annotations

import ast
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import tree_sitter
from tree_sitter_language_pack import get_language

from app.core.security import redact_secrets


@dataclass
class ParsedEntity:
    entity_type: str  # module | class | function | method | endpoint | model | worker | event_producer | event_consumer | config | test | entrypoint | integration
    name: str
    qualified_name: str
    file_path: str
    start_line: int
    end_line: int
    language: str
    signature: str | None = None
    docstring: str | None = None
    decorators: list[str] = field(default_factory=list)
    complexity: int = 1
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class ParsedRelationship:
    source_name: str
    target_name: str
    relationship_type: str  # calls | imports | inherits | api_invokes | consumes_event | produces_event | references_model | repo_depends_on | service_communicates
    is_inferred: bool = False
    confidence: float = 1.0
    evidence_file: str | None = None
    evidence_line: int | None = None
    evidence_snippet: str | None = None


@dataclass
class FileParseResult:
    file_path: str
    language: str
    line_count: int
    entities: list[ParsedEntity] = field(default_factory=list)
    relationships: list[ParsedRelationship] = field(default_factory=list)
    imports: list[str] = field(default_factory=list)
    design_patterns: list[str] = field(default_factory=list)
    integrations: list[str] = field(default_factory=list)
    resilience_signals: dict[str, bool] = field(default_factory=dict)


# Language registry mapping our normalized language names to tree-sitter grammar names
TREE_SITTER_GRAMMARS: dict[str, str] = {
    "python": "python",
    "javascript": "javascript",
    "typescript": "typescript",
    "tsx": "tsx",
    "java": "java",
    "go": "go",
    "cpp": "cpp",
    "c_sharp": "csharp",
    "rust": "rust",
    "php": "php",
}

# Tree-sitter node types per language for extensible AST traversal
LANGUAGE_NODE_SPEC: dict[str, dict[str, set[str]]] = {
    "python": {
        "class": {"class_definition"},
        "function": {"function_definition"},
        "import": {"import_statement", "import_from_statement"},
        "call": {"call"},
    },
    "javascript": {
        "class": {"class_declaration"},
        "function": {"function_declaration", "method_definition", "arrow_function"},
        "import": {"import_statement"},
        "call": {"call_expression"},
    },
    "typescript": {
        "class": {"class_declaration", "interface_declaration", "type_alias_declaration"},
        "function": {"function_declaration", "method_definition", "arrow_function"},
        "import": {"import_statement"},
        "call": {"call_expression"},
    },
    "tsx": {
        "class": {"class_declaration", "interface_declaration", "type_alias_declaration"},
        "function": {"function_declaration", "method_definition", "arrow_function"},
        "import": {"import_statement"},
        "call": {"call_expression"},
    },
    "java": {
        "class": {"class_declaration", "interface_declaration", "enum_declaration"},
        "function": {"method_declaration", "constructor_declaration"},
        "import": {"import_declaration"},
        "call": {"method_invocation"},
    },
    "go": {
        "class": {"type_spec"},
        "function": {"function_declaration", "method_declaration"},
        "import": {"import_spec"},
        "call": {"call_expression"},
    },
    "cpp": {
        "class": {"class_specifier", "struct_specifier"},
        "function": {"function_definition"},
        "import": {"preproc_include"},
        "call": {"call_expression"},
    },
    "c_sharp": {
        "class": {"class_declaration", "interface_declaration", "struct_declaration", "record_declaration"},
        "function": {"method_declaration", "constructor_declaration"},
        "import": {"using_directive"},
        "call": {"invocation_expression"},
    },
    "rust": {
        "class": {"struct_item", "enum_item", "trait_item", "impl_item"},
        "function": {"function_item"},
        "import": {"use_declaration"},
        "call": {"call_expression"},
    },
    "php": {
        "class": {"class_declaration", "interface_declaration", "trait_declaration"},
        "function": {"function_definition", "method_declaration"},
        "import": {"namespace_use_declaration"},
        "call": {"function_call_expression", "member_call_expression"},
    },
}

EXTERNAL_INTEGRATION_SIGNATURES: dict[str, tuple[str, str]] = {
    "redis": ("Redis", "caching / pub-sub / broker"),
    "ioredis": ("Redis", "caching / pub-sub"),
    "psycopg": ("PostgreSQL", "relational database"),
    "asyncpg": ("PostgreSQL", "async relational database"),
    "sqlalchemy": ("SQLAlchemy ORM", "database ORM"),
    "prisma": ("Prisma", "database ORM"),
    "mongoose": ("MongoDB", "document database"),
    "pymongo": ("MongoDB", "document database"),
    "duckdb": ("DuckDB", "in-process analytical SQL"),
    "kafka": ("Apache Kafka", "event streaming"),
    "kafkajs": ("Apache Kafka", "event streaming"),
    "confluent_kafka": ("Apache Kafka", "event streaming"),
    "aiokafka": ("Apache Kafka", "async event streaming"),
    "pika": ("RabbitMQ", "message queue"),
    "amqplib": ("RabbitMQ", "message queue"),
    "nats": ("NATS", "cloud-native messaging"),
    "celery": ("Celery", "distributed task queue"),
    "bullmq": ("BullMQ", "background job queue"),
    "grpc": ("gRPC", "inter-service RPC"),
    "graphql": ("GraphQL", "API query layer"),
    "airflow": ("Apache Airflow", "workflow DAG orchestration"),
    "dagster": ("Dagster", "data asset orchestration"),
    "prefect": ("Prefect", "data workflow orchestration"),
    "pyspark": ("Apache Spark", "distributed data processing"),
    "polars": ("Polars", "vectorized DataFrame engine"),
    "pandas": ("Pandas", "tabular data manipulation"),
    "torch": ("PyTorch", "deep learning & model training"),
    "sklearn": ("scikit-learn", "classical ML pipelines"),
    "mlflow": ("MLflow", "experiment tracking & model registry"),
    "ray": ("Ray", "distributed compute & ML"),
    "boto3": ("AWS SDK", "cloud services"),
    "stripe": ("Stripe", "payments"),
    "openai": ("OpenAI", "LLM provider"),
    "anthropic": ("Anthropic", "LLM provider"),
    "litellm": ("LiteLLM", "multi-LLM gateway"),
    "langgraph": ("LangGraph", "AI workflow orchestration"),
    "httpx": ("HTTP Client", "external HTTP calls"),
    "axios": ("Axios HTTP", "external HTTP calls"),
    "zustand": ("Zustand", "client state management"),
    "@tanstack/react-query": ("TanStack Query", "server-state caching"),
    "neo4j": ("Neo4j", "graph database"),
    "elasticsearch": ("Elasticsearch", "search engine"),
    "pgvector": ("pgvector", "vector similarity search"),
}

ENDPOINT_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"@(?:app|router|bp)\.(get|post|put|delete|patch|options|route)\(\s*['\"]([^'\"]+)['\"]", re.I), "python_web"),
    (re.compile(r"(?:app|router|fastify|server)\.(get|post|put|delete|patch)\(\s*['\"]([^'\"]+)['\"]", re.I), "node_web"),
    (re.compile(r"@(Get|Post|Put|Delete|Patch)\(\s*['\"]?([^'\")*]*)['\"]?\s*\)"), "nestjs_web"),
    (re.compile(r"@(GetMapping|PostMapping|PutMapping|DeleteMapping|PatchMapping|RequestMapping)\(\s*(?:value\s*=\s*)?['\"]([^'\"]+)['\"]"), "spring_web"),
    (re.compile(r"\.(GET|POST|PUT|DELETE|PATCH|HandleFunc)\(\s*['\"]([^'\"]+)['\"]"), "go_web"),
    (re.compile(r"#\[(get|post|put|delete|patch)\(\s*['\"]([^'\"]+)['\"]"), "rust_web"),
    (re.compile(r"export\s+(?:async\s+)?function\s+(GET|POST|PUT|DELETE|PATCH)\b"), "nextjs_route"),
]

EVENT_PRODUCE_PATTERNS = [
    re.compile(r"\.(?:produce|send|send_and_wait|publish|basic_publish|emit|delay|apply_async|add)\(\s*['\"]([^'\"]+)['\"]"),
    re.compile(r"(?:topic|routing_key|subject|exchange)\s*=\s*['\"]([^'\"]+)['\"]"),
]

EVENT_CONSUME_PATTERNS = [
    re.compile(r"@(?:celery|celery_app|app|shared_task|task)\b"),
    re.compile(r"(?:KafkaConsumer|AIOKafkaConsumer|subscribe|consume|basic_consume|on_message|new\s+Worker)\(\s*['\"]([^'\"]+)['\"]"),
]


_PARSER_CACHE: dict[str, tree_sitter.Parser] = {}


def _get_ts_parser(language: str) -> tree_sitter.Parser | None:
    grammar = TREE_SITTER_GRAMMARS.get(language)
    if not grammar:
        return None
    if grammar in _PARSER_CACHE:
        return _PARSER_CACHE[grammar]
    try:
        ts_lang = get_language(grammar)
        parser = tree_sitter.Parser(ts_lang)
        _PARSER_CACHE[grammar] = parser
        return parser
    except Exception:
        return None


def _node_text(node: Any, source_bytes: bytes) -> str:
    return source_bytes[node.start_byte : node.end_byte].decode("utf-8", errors="ignore")


def _extract_node_name(node: Any, source_bytes: bytes) -> str | None:
    name_node = node.child_by_field_name("name")
    if name_node is not None:
        return _node_text(name_node, source_bytes).strip()
    # For arrow functions assigned to variable_declarator: const foo = () => ...
    parent = node.parent
    if parent is not None and parent.type in ("variable_declarator", "pair", "assignment_expression"):
        left = parent.child_by_field_name("name") or parent.child_by_field_name("left") or parent.child_by_field_name("key")
        if left is not None:
            return _node_text(left, source_bytes).strip()
    return None


def _estimate_complexity(code: str) -> int:
    keywords = re.findall(r"\b(if|elif|else if|for|while|case|catch|except|&&|\|\||\?)\b", code)
    return 1 + len(keywords)


def _is_test_file(rel_path: str) -> bool:
    lower = rel_path.lower()
    return (
        "/tests/" in f"/{lower}"
        or "/test/" in f"/{lower}"
        or "/__tests__/" in f"/{lower}"
        or Path(lower).name.startswith("test_")
        or lower.endswith(("_test.py", "_test.go", ".test.ts", ".test.tsx", ".spec.ts", ".spec.tsx", ".test.js", "test.java"))
    )


def _is_entrypoint_file(rel_path: str, text: str) -> bool:
    name = Path(rel_path).name.lower()
    if name in ("main.py", "app.py", "server.py", "wsgi.py", "asgi.py", "manage.py", "index.ts", "server.ts", "main.ts", "main.go", "main.rs", "program.cs", "application.java"):
        return True
    if 'if __name__ == "__main__"' in text or "if __name__ == '__main__'" in text:
        return True
    if re.search(r"\bfunc\s+main\s*\(\)", text) or re.search(r"\bfn\s+main\s*\(\)", text):
        return True
    if "FastAPI(" in text or "express()" in text or "SpringApplication.run" in text:
        return True
    return False


def _detect_design_patterns(text: str, entities: list[ParsedEntity]) -> list[str]:
    patterns: set[str] = set()
    if "Depends(" in text or "@Inject" in text or ("constructor(" in text and "private readonly" in text):
        patterns.add("Dependency Injection")
    if "Middleware" in text or "app.use(" in text or "add_middleware" in text or "Router::new" in text and ".layer(" in text:
        patterns.add("Middleware / Pipeline")
    if any(e.name.endswith("Repository") for e in entities):
        patterns.add("Repository Pattern")
    if any(e.name.endswith("Factory") or e.name.startswith("create_") for e in entities):
        patterns.add("Factory Pattern")
    if any(e.name.endswith("Strategy") or e.name.endswith("Policy") for e in entities):
        patterns.add("Strategy Pattern")
    if any(e.name.endswith("Service") for e in entities):
        patterns.add("Service Layer")
    if any(e.entity_type in ("event_producer", "event_consumer", "worker") for e in entities):
        patterns.add("Event-Driven / Async Workers")
    if any(e.entity_type in ("pipeline", "ml_model") for e in entities) or "DAG(" in text or "@dag" in text or "@asset" in text or "@flow" in text:
        patterns.add("Pipeline / DAG Orchestration")
    if any(e.entity_type == "ui_hook" for e in entities):
        patterns.add("Composable UI Hooks")
    if "@dataclass" in text or "BaseModel" in text or "z.object(" in text:
        patterns.add("DTO / Schema Validation")
    if "StateGraph(" in text:
        patterns.add("State Machine / Graph Workflow")
    if re.search(r"\b(CircuitBreaker|circuit_breaker|pybreaker|opossum)\b", text):
        patterns.add("Circuit Breaker")
    if re.search(r"\b(CommandHandler|QueryHandler|EventBus|CQRS)\b", text):
        patterns.add("CQRS / Command-Query Separation")
    return sorted(patterns)


def _detect_resilience_signals(text: str) -> dict[str, bool]:
    """Identify verified operational & failure-handling mechanisms present in source code."""
    lower = text.lower()
    return {
        "has_exception_handling": bool(re.search(r"\b(try\s*:|except\b|catch\s*\(|recover\s*\()", text)),
        "has_retries": bool(re.search(r"\b(retry|retries|autoretry|backoff|tenacity|max_retries)\b", lower)),
        "has_timeouts": bool(re.search(r"\b(timeout|deadline|abortcontroller|context\.withtimeout)\b", lower)),
        "has_transactions": bool(re.search(r"\b(rollback|begin_nested|transaction|atomic|commit\()\b", lower)),
        "has_idempotency": bool(re.search(r"\b(idempotenc|idempotent|dedup|on_conflict|upsert)\b", lower)),
        "has_rate_limiting": bool(re.search(r"\b(rate_limit|ratelimit|throttle|429)\b", lower)),
        "has_circuit_breaker_or_fallback": bool(re.search(r"\b(fallback|circuit_breaker|degrade)\b", lower)),
    }


def _extract_python_model_details(node: ast.ClassDef, source_lines: list[str]) -> tuple[list[str], list[str], list[tuple[str, int, str]]]:
    """Extract business fields, table name, and ForeignKey / relationship links from Python data models."""
    fields: list[str] = []
    fk_targets: list[tuple[str, int, str]] = []
    table_names: list[str] = []

    for stmt in node.body:
        line_no = getattr(stmt, "lineno", node.lineno)
        snippet = source_lines[line_no - 1].strip()[:180] if line_no <= len(source_lines) else ""
        if isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
            fname = stmt.target.id
            if not fname.startswith("_"):
                fields.append(fname)
            val_str = ast.unparse(stmt.value) if stmt.value else ""
            ann_str = ast.unparse(stmt.annotation) if stmt.annotation else ""
            for m in re.finditer(r"ForeignKey\(\s*['\"]([A-Za-z0-9_]+)\.", val_str):
                fk_targets.append((m.group(1), line_no, snippet))
            if "relationship(" in val_str:
                for m in re.finditer(r"Mapped\[\s*(?:list\[)?([A-Z][A-Za-z0-9_]+)", ann_str):
                    fk_targets.append((m.group(1), line_no, snippet))
        elif isinstance(stmt, ast.Assign):
            for t in stmt.targets:
                if isinstance(t, ast.Name):
                    if t.id == "__tablename__" and isinstance(stmt.value, ast.Constant) and isinstance(stmt.value.value, str):
                        table_names.append(stmt.value.value)
                    elif not t.id.startswith("_"):
                        fields.append(t.id)
                        val_str = ast.unparse(stmt.value)
                        for m in re.finditer(r"ForeignKey\(\s*['\"]([A-Za-z0-9_]+)\.", val_str):
                            fk_targets.append((m.group(1), line_no, snippet))
                        for m in re.finditer(r"(?:ForeignKey|OneToOneField|ManyToManyField)\(\s*['\"]?([A-Z][A-Za-z0-9_]+)", val_str):
                            fk_targets.append((m.group(1), line_no, snippet))
    return fields[:25], table_names, fk_targets


OPERATIONAL_TABLE_KEYWORDS = (
    "auditlog",
    "usagelog",
    "llmusage",
    "outbox",
    "processedevent",
    "integrationevent",
    "systemconfig",
    "alembic",
    "migration",
    "ratelimit",
    "eventlog",
    "healthcheck",
)

INFRA_CLASS_NAMES = {"Base", "DeclarativeBase", "AsyncBase", "ModelBase", "SQLModel"}


def _classify_python_class(node: ast.ClassDef, bases: list[str], rel_path: str, table_names: list[str]) -> tuple[str, str]:
    """Accurately classify Python classes: domain model vs operational model vs schema vs enum vs infrastructure vs service vs class.

    Returns (entity_type, classification).
    """
    base_str = " ".join(bases)
    lower_path = rel_path.lower()
    lower_name = node.name.lower()

    # 1. SQLAlchemy DeclarativeBase / ORM Base abstractions are INFRASTRUCTURE, never business entities!
    if node.name in INFRA_CLASS_NAMES or any(b in ("DeclarativeBase", "AsyncAttrs") for b in bases):
        return "infrastructure", "infrastructure"

    # 2. State / Status Enums (crucial for verified State Diagrams!)
    if any(b in ("Enum", "StrEnum", "IntEnum") or b.endswith(".Enum") for b in bases):
        return "enum", "domain_enum"

    # 3. Pydantic / Request-Response Schemas (NEVER persistent DB models!)
    if any(b in ("BaseModel", "BaseSettings", "TypedDict") or b.endswith(".BaseModel") for b in bases):
        return "schema", "api_schema"

    # 4. Persistent ORM / Database Models
    is_orm_model = (
        bool(table_names)
        or any(
            b in ("Base", "Model", "models.Model", "SQLModel", "db.Model", "Document")
            or b.endswith((".Model", ".Base"))
            for b in bases
        )
    )
    if is_orm_model and "schema" not in lower_path:
        if any(k in lower_name for k in OPERATIONAL_TABLE_KEYWORDS):
            return "model", "operational_model"
        return "model", "domain_entity"

    # 4b. ML / Deep Learning Model classes (PyTorch nn.Module, Keras Model, sklearn BaseEstimator)
    if any(b in ("nn.Module", "Module", "BaseEstimator", "TransformerMixin", "LightningModule") or b.endswith(".Module") for b in bases):
        return "ml_model", "ml_model"

    # 5. Services / Integrations / Infrastructure
    if node.name.endswith("Service") or "/services/" in f"/{lower_path}":
        return "class", "service"
    if any(k in lower_name for k in ("client", "provider", "gateway", "adapter", "webhook")) or "/integrations/" in f"/{lower_path}":
        return "class", "integration"
    if any(k in lower_name for k in ("middleware", "limiter", "cache", "engine", "config", "settings")):
        return "infrastructure", "infrastructure"
    if "Exception" in base_str or "Error" in base_str:
        return "class", "error_type"

    return "class", "component"


def _extract_python_enum_values(node: ast.ClassDef) -> list[str]:
    values: list[str] = []
    for stmt in node.body:
        if isinstance(stmt, ast.Assign):
            for t in stmt.targets:
                if isinstance(t, ast.Name) and not t.id.startswith("_"):
                    if isinstance(stmt.value, ast.Constant) and isinstance(stmt.value.value, str):
                        values.append(stmt.value.value)
                    else:
                        values.append(t.id.lower())
    return values[:20]


def _extract_python_crud_ops(
    fn_node: ast.FunctionDef | ast.AsyncFunctionDef,
    lines: list[str],
) -> list[tuple[str, str, int, str]]:
    """Trace ACTUAL ORM create / read / update / delete operations instead of guessing from imports.

    Returns list of (operation_rel_type, target_model_name, line_no, snippet).
    """
    ops: list[tuple[str, str, int, str]] = []
    seen: set[tuple[str, str]] = set()
    # Track local variable -> model class instantiated inside this function (e.g., call = Call(...))
    var_to_model: dict[str, str] = {}

    for sub in ast.walk(fn_node):
        line_no = getattr(sub, "lineno", fn_node.lineno)
        snip = lines[line_no - 1].strip()[:180] if line_no <= len(lines) else ""

        # Track instantiations: obj = ModelName(...)
        if isinstance(sub, ast.Assign) and isinstance(sub.value, ast.Call):
            if isinstance(sub.value.func, ast.Name) and sub.value.func.id[:1].isupper() and len(sub.value.func.id) > 2:
                mname = sub.value.func.id
                for t in sub.targets:
                    if isinstance(t, ast.Name):
                        var_to_model[t.id] = mname

        # Detect status/state mutations on tracked model instances: call.status = ...
        if isinstance(sub, ast.Assign):
            for t in sub.targets:
                if isinstance(t, ast.Attribute) and isinstance(t.value, ast.Name):
                    mname = var_to_model.get(t.value.id)
                    if mname and t.attr in ("status", "state", "stage", "phase", "completed_at", "ended_at", "error", "result"):
                        key = ("updates_record", mname)
                        if key not in seen:
                            seen.add(key)
                            ops.append(("updates_record", mname, line_no, snip))

        if isinstance(sub, ast.Call):
            fn_name = (
                sub.func.attr
                if isinstance(sub.func, ast.Attribute)
                else (sub.func.id if isinstance(sub.func, ast.Name) else "")
            )
            # db.add(Model(...)) or db.add(var)
            if fn_name in ("add", "add_all", "create", "bulk_save_objects") and sub.args:
                arg0 = sub.args[0]
                target_m = None
                if isinstance(arg0, ast.Call) and isinstance(arg0.func, ast.Name) and arg0.func.id[:1].isupper():
                    target_m = arg0.func.id
                elif isinstance(arg0, ast.Name) and arg0.id in var_to_model:
                    target_m = var_to_model[arg0.id]
                if target_m:
                    key = ("creates_record", target_m)
                    if key not in seen:
                        seen.add(key)
                        ops.append(("creates_record", target_m, line_no, snip))

            # select(Model), db.get(Model, id), db.query(Model)
            elif fn_name in ("select", "get", "query", "scalar", "scalars") and sub.args:
                arg0 = sub.args[0]
                if isinstance(arg0, ast.Name) and arg0.id[:1].isupper() and len(arg0.id) > 2:
                    key = ("reads_record", arg0.id)
                    if key not in seen:
                        seen.add(key)
                        ops.append(("reads_record", arg0.id, line_no, snip))
                elif isinstance(arg0, ast.Attribute) and isinstance(arg0.value, ast.Name) and arg0.value.id[:1].isupper():
                    key = ("reads_record", arg0.value.id)
                    if key not in seen:
                        seen.add(key)
                        ops.append(("reads_record", arg0.value.id, line_no, snip))

            # update(Model)
            elif fn_name == "update" and sub.args:
                arg0 = sub.args[0]
                if isinstance(arg0, ast.Name) and arg0.id[:1].isupper():
                    key = ("updates_record", arg0.id)
                    if key not in seen:
                        seen.add(key)
                        ops.append(("updates_record", arg0.id, line_no, snip))

            # db.delete(var) or delete(Model)
            elif fn_name == "delete" and sub.args:
                arg0 = sub.args[0]
                target_m = None
                if isinstance(arg0, ast.Name):
                    if arg0.id in var_to_model:
                        target_m = var_to_model[arg0.id]
                    elif arg0.id[:1].isupper():
                        target_m = arg0.id
                if target_m:
                    key = ("deletes_record", target_m)
                    if key not in seen:
                        seen.add(key)
                        ops.append(("deletes_record", target_m, line_no, snip))

    return ops


def _parse_python_enriched(rel_path: str, source: str, result: FileParseResult) -> None:
    """Use Python stdlib AST to obtain exact signatures, docstrings, decorators, bases, and call graphs."""
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return

    module_name = rel_path.replace("/", ".").removesuffix(".py")
    lines = source.splitlines()

    def _get_call_name(call_node: ast.Call) -> str | None:
        if isinstance(call_node.func, ast.Name):
            return call_node.func.id
        if isinstance(call_node.func, ast.Attribute):
            return call_node.func.attr
        return None

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                result.imports.append(alias.name)
                result.relationships.append(
                    ParsedRelationship(
                        source_name=module_name,
                        target_name=alias.name,
                        relationship_type="imports",
                        is_inferred=False,
                        evidence_file=rel_path,
                        evidence_line=node.lineno,
                        evidence_snippet=lines[node.lineno - 1].strip() if node.lineno <= len(lines) else None,
                    )
                )
        elif isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            if mod:
                result.imports.append(mod)
                result.relationships.append(
                    ParsedRelationship(
                        source_name=module_name,
                        target_name=mod,
                        relationship_type="imports",
                        is_inferred=False,
                        evidence_file=rel_path,
                        evidence_line=node.lineno,
                        evidence_snippet=lines[node.lineno - 1].strip() if node.lineno <= len(lines) else None,
                    )
                )

    def _visit_body(body: list[ast.stmt], class_name: str | None = None) -> None:
        for node in body:
            if isinstance(node, ast.ClassDef):
                bases = [ast.unparse(b) for b in node.bases] if node.bases else []
                decorators = [f"@{ast.unparse(d)}" for d in node.decorator_list]
                qual = f"{module_name}.{node.name}"
                model_fields, table_names, fk_targets = _extract_python_model_details(node, lines)
                entity_type, classification = _classify_python_class(node, bases, rel_path, table_names)
                sig = f"class {node.name}({', '.join(bases)})" if bases else f"class {node.name}"
                extra_meta: dict[str, Any] = {"bases": bases, "classification": classification}
                if entity_type == "model":
                    extra_meta["fields"] = model_fields
                    if table_names:
                        extra_meta["table_name"] = table_names[0]
                    for fk_target, fk_line, fk_snip in fk_targets:
                        if fk_target.lower() != node.name.lower():
                            result.relationships.append(
                                ParsedRelationship(
                                    source_name=node.name,
                                    target_name=fk_target,
                                    relationship_type="references_model",
                                    is_inferred=False,
                                    evidence_file=rel_path,
                                    evidence_line=fk_line,
                                    evidence_snippet=fk_snip,
                                )
                            )
                elif entity_type == "enum":
                    extra_meta["enum_values"] = _extract_python_enum_values(node)
                elif entity_type == "schema":
                    extra_meta["fields"] = model_fields
                result.entities.append(
                    ParsedEntity(
                        entity_type=entity_type,
                        name=node.name,
                        qualified_name=qual,
                        file_path=rel_path,
                        start_line=node.lineno,
                        end_line=getattr(node, "end_lineno", node.lineno) or node.lineno,
                        language="python",
                        signature=sig,
                        docstring=ast.get_docstring(node),
                        decorators=decorators,
                        complexity=1 + len(node.body),
                        metadata=extra_meta,
                    )
                )
                for b in bases:
                    result.relationships.append(
                        ParsedRelationship(
                            source_name=node.name,
                            target_name=b,
                            relationship_type="inherits",
                            is_inferred=False,
                            evidence_file=rel_path,
                            evidence_line=node.lineno,
                            evidence_snippet=sig,
                        )
                    )
                _visit_body(node.body, class_name=node.name)

            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                decorators = [f"@{ast.unparse(d)}" for d in node.decorator_list]
                args_str = ast.unparse(node.args)
                ret_str = f" -> {ast.unparse(node.returns)}" if node.returns else ""
                prefix = "async def" if isinstance(node, ast.AsyncFunctionDef) else "def"
                sig = f"{prefix} {node.name}({args_str}){ret_str}"
                qual = f"{module_name}.{class_name}.{node.name}" if class_name else f"{module_name}.{node.name}"

                entity_type = "method" if class_name else "function"
                meta: dict[str, Any] = {"is_async": isinstance(node, ast.AsyncFunctionDef)}

                for dec in decorators:
                    ep_match = re.search(r"@(?:app|router|bp)\.(get|post|put|delete|patch|route)\(\s*['\"]([^'\"]+)['\"]", dec, re.I)
                    if ep_match:
                        entity_type = "endpoint"
                        meta["http_method"] = ep_match.group(1).upper()
                        meta["route_path"] = ep_match.group(2)
                    elif any(tok in dec.lower() for tok in ("celery", "shared_task", ".task", "dramatiq.actor")):
                        entity_type = "worker"
                    elif any(tok in dec.lower() for tok in ("@dag", "@flow", "@asset", "@op", "@solid")):
                        entity_type = "pipeline"
                    elif any(tok in dec.lower() for tok in (".command", "click.command", "typer")):
                        entity_type = "cli_command"

                if _is_test_file(rel_path) and node.name.startswith("test_"):
                    entity_type = "test"

                end_line = getattr(node, "end_lineno", node.lineno) or node.lineno
                fn_code = "\n".join(lines[node.lineno - 1 : end_line])

                result.entities.append(
                    ParsedEntity(
                        entity_type=entity_type,
                        name=node.name,
                        qualified_name=qual,
                        file_path=rel_path,
                        start_line=node.lineno,
                        end_line=end_line,
                        language="python",
                        signature=sig,
                        docstring=ast.get_docstring(node),
                        decorators=decorators,
                        complexity=_estimate_complexity(fn_code),
                        metadata=meta,
                    )
                )

                # Extract ACTUAL verified CRUD data operations (create / read / update / delete)
                for op_type, target_model, op_line, op_snip in _extract_python_crud_ops(node, lines):
                    result.relationships.append(
                        ParsedRelationship(
                            source_name=node.name,
                            target_name=target_model,
                            relationship_type=op_type,
                            is_inferred=False,
                            evidence_file=rel_path,
                            evidence_line=op_line,
                            evidence_snippet=op_snip,
                        )
                    )

                # Extract observed calls inside this function/method
                seen_calls: set[str] = set()
                for sub in ast.walk(node):
                    if isinstance(sub, ast.Call):
                        callee = _get_call_name(sub)
                        if callee and callee != node.name and callee not in seen_calls and len(callee) > 1:
                            seen_calls.add(callee)
                            rel_type = "api_invokes" if entity_type == "endpoint" else "calls"
                            result.relationships.append(
                                ParsedRelationship(
                                    source_name=node.name,
                                    target_name=callee,
                                    relationship_type=rel_type,
                                    is_inferred=False,
                                    evidence_file=rel_path,
                                    evidence_line=sub.lineno,
                                    evidence_snippet=lines[sub.lineno - 1].strip()[:180] if sub.lineno <= len(lines) else None,
                                )
                            )

    _visit_body(tree.body)


def _parse_with_tree_sitter(rel_path: str, language: str, source: str, result: FileParseResult) -> None:
    """Tree-sitter AST extraction for JS, TS/TSX, Java, Go, C++, C#, Rust, PHP, and fallback Python."""
    parser = _get_ts_parser(language)
    spec = LANGUAGE_NODE_SPEC.get(language)
    if not parser or not spec:
        return

    source_bytes = source.encode("utf-8", errors="ignore")
    tree = parser.parse(source_bytes)
    lines = source.splitlines()
    module_name = rel_path.replace("/", ".")

    def _walk(node: Any, enclosing_class: str | None = None, enclosing_fn: str | None = None) -> None:
        ntype = node.type
        start_line = node.start_point[0] + 1
        end_line = node.end_point[0] + 1

        if ntype in spec["import"]:
            raw_imp = _node_text(node, source_bytes).strip()
            # Extract quoted module path or dotted identifier
            m = re.search(r"['\"]([^'\"]+)['\"]", raw_imp) or re.search(r"(?:import|use|using)\s+([A-Za-z0-9_.:/\\-]+)", raw_imp)
            target = m.group(1) if m else raw_imp[:80]
            result.imports.append(target)
            result.relationships.append(
                ParsedRelationship(
                    source_name=module_name,
                    target_name=target,
                    relationship_type="imports",
                    is_inferred=False,
                    evidence_file=rel_path,
                    evidence_line=start_line,
                    evidence_snippet=raw_imp[:180],
                )
            )

        elif ntype in spec["class"]:
            cname = _extract_node_name(node, source_bytes)
            if cname:
                first_line = lines[start_line - 1].strip() if start_line <= len(lines) else cname
                lower_path = rel_path.lower()
                # NEVER misclassify TypeScript interfaces/types (especially frontend types) as persistent DB models!
                if ntype in ("interface_declaration", "type_alias_declaration"):
                    etype = "frontend_type" if any(k in lower_path for k in ("frontend/", "web/", "client/", "ui/", "src/types", ".tsx")) else "schema"
                    classification = etype
                else:
                    prev_line = lines[start_line - 2].strip() if start_line >= 2 and start_line - 2 < len(lines) else ""
                    header_ctx = f"{prev_line} {first_line}"
                    is_db_model = any(
                        k in header_ctx for k in ("@Entity(", "@Entity ", "gorm.Model", "new Schema(", "extends Model")
                    ) and not any(k in lower_path for k in ("frontend/", "src/types"))
                    etype = "model" if is_db_model else "class"
                    classification = "domain_entity" if is_db_model else "component"
                result.entities.append(
                    ParsedEntity(
                        entity_type=etype,
                        name=cname,
                        qualified_name=f"{module_name}.{cname}",
                        file_path=rel_path,
                        start_line=start_line,
                        end_line=end_line,
                        language=language,
                        signature=first_line[:220],
                        complexity=max(1, (end_line - start_line) // 8),
                        metadata={"classification": classification},
                    )
                )
                enclosing_class = cname

        elif ntype in spec["function"]:
            fname = _extract_node_name(node, source_bytes)
            if fname and len(fname) > 1:
                first_line = lines[start_line - 1].strip() if start_line <= len(lines) else fname
                snippet = _node_text(node, source_bytes)
                etype = "method" if enclosing_class else "function"
                fn_meta: dict[str, Any] = {}
                if _is_test_file(rel_path):
                    etype = "test"
                elif language in ("typescript", "tsx", "javascript") and rel_path.endswith(("route.ts", "route.js")) and fname in ("GET", "POST", "PUT", "DELETE", "PATCH"):
                    etype = "endpoint"
                    fn_meta["http_method"] = fname
                    fn_meta["route_path"] = rel_path
                elif language in ("tsx", "typescript", "javascript") and not enclosing_class:
                    low_p = rel_path.lower()
                    if fname.startswith("use") and len(fname) > 3 and fname[3:4].isupper():
                        etype = "ui_hook"
                    elif low_p.endswith(("page.tsx", "page.jsx")) or any(seg in f"/{low_p}" for seg in ("/pages/", "/views/", "/routes/")) and fname[:1].isupper():
                        etype = "ui_page"
                        fn_meta["ui_route"] = rel_path
                    elif language == "tsx" and fname[:1].isupper():
                        etype = "ui_component"
                result.entities.append(
                    ParsedEntity(
                        entity_type=etype,
                        name=fname,
                        qualified_name=f"{module_name}.{enclosing_class}.{fname}" if enclosing_class else f"{module_name}.{fname}",
                        file_path=rel_path,
                        start_line=start_line,
                        end_line=end_line,
                        language=language,
                        signature=first_line[:220],
                        complexity=_estimate_complexity(snippet),
                        metadata=fn_meta,
                    )
                )
                enclosing_fn = fname

        elif ntype in spec["call"] and enclosing_fn:
            raw_call = _node_text(node, source_bytes)
            callee_match = re.match(r"^(?:[A-Za-z0-9_]+\.)*([A-Za-z_][A-Za-z0-9_]*)\s*\(", raw_call)
            if callee_match:
                callee = callee_match.group(1)
                if callee != enclosing_fn and callee not in ("if", "for", "while", "switch", "return", "console", "log"):
                    result.relationships.append(
                        ParsedRelationship(
                            source_name=enclosing_fn,
                            target_name=callee,
                            relationship_type="calls",
                            is_inferred=False,
                            evidence_file=rel_path,
                            evidence_line=start_line,
                            evidence_snippet=lines[start_line - 1].strip()[:180] if start_line <= len(lines) else None,
                        )
                    )

        for child in node.children:
            _walk(child, enclosing_class=enclosing_class, enclosing_fn=enclosing_fn)

    _walk(tree.root_node)


def parse_source_file(rel_path: str, language: str, raw_content: str) -> FileParseResult:
    """Parse a single source file using Tree-sitter + language-specific analyzers."""
    cleaned = redact_secrets(raw_content)
    lines = cleaned.splitlines()
    result = FileParseResult(
        file_path=rel_path,
        language=language,
        line_count=len(lines),
    )

    # Always add a module entity for navigable directory/module structure
    module_type = "config" if language in ("json", "yaml", "toml", "dockerfile", "makefile") else (
        "test" if _is_test_file(rel_path) else ("entrypoint" if _is_entrypoint_file(rel_path, cleaned) else "module")
    )
    result.entities.append(
        ParsedEntity(
            entity_type=module_type,
            name=Path(rel_path).name,
            qualified_name=rel_path,
            file_path=rel_path,
            start_line=1,
            end_line=max(1, len(lines)),
            language=language,
            signature=f"{module_type}: {rel_path}",
            complexity=1,
        )
    )

    if language == "python":
        _parse_python_enriched(rel_path, cleaned, result)
        if len(result.entities) <= 1:
            _parse_with_tree_sitter(rel_path, language, cleaned, result)
    elif language in TREE_SITTER_GRAMMARS:
        _parse_with_tree_sitter(rel_path, language, cleaned, result)
    elif language == "prisma":
        for idx, line in enumerate(lines, start=1):
            m = re.match(r"^\s*model\s+(\w+)\s*\{", line)
            if m:
                result.entities.append(
                    ParsedEntity(
                        entity_type="model",
                        name=m.group(1),
                        qualified_name=f"{rel_path}.{m.group(1)}",
                        file_path=rel_path,
                        start_line=idx,
                        end_line=idx + 5,
                        language="prisma",
                        signature=line.strip(),
                        metadata={"classification": "domain_entity"},
                    )
                )
    elif language == "protobuf":
        current_svc = None
        for idx, line in enumerate(lines, start=1):
            sm = re.match(r"^\s*service\s+(\w+)\s*\{", line)
            if sm:
                current_svc = sm.group(1)
                result.entities.append(
                    ParsedEntity(
                        entity_type="class",
                        name=current_svc,
                        qualified_name=f"{rel_path}.{current_svc}",
                        file_path=rel_path,
                        start_line=idx,
                        end_line=min(len(lines), idx + 10),
                        language="protobuf",
                        signature=line.strip(),
                        metadata={"classification": "rpc_service"},
                    )
                )
            rm = re.match(r"^\s*rpc\s+(\w+)\s*\(([^)]+)\)\s*returns\s*\(([^)]+)\)", line)
            if rm:
                rpc_name = f"{current_svc}.{rm.group(1)}" if current_svc else rm.group(1)
                result.entities.append(
                    ParsedEntity(
                        entity_type="endpoint",
                        name=rpc_name,
                        qualified_name=f"{rel_path}:{rpc_name}",
                        file_path=rel_path,
                        start_line=idx,
                        end_line=idx,
                        language="protobuf",
                        signature=line.strip()[:220],
                        metadata={"http_method": "RPC", "route_path": rpc_name, "framework": "gRPC"},
                    )
                )
    elif language == "graphql":
        for idx, line in enumerate(lines, start=1):
            tm = re.match(r"^\s*type\s+(Query|Mutation|Subscription|\w+)\s*\{", line)
            if tm:
                tname = tm.group(1)
                etype = "endpoint" if tname in ("Query", "Mutation", "Subscription") else "schema"
                result.entities.append(
                    ParsedEntity(
                        entity_type=etype,
                        name=tname,
                        qualified_name=f"{rel_path}.{tname}",
                        file_path=rel_path,
                        start_line=idx,
                        end_line=min(len(lines), idx + 8),
                        language="graphql",
                        signature=line.strip(),
                        metadata={"http_method": "GQL", "route_path": tname} if etype == "endpoint" else {},
                    )
                )
    elif language == "sql":
        # Detect SQL tables and dbt model transformations (`ref('...')` / `source('...')`)
        model_stem = Path(rel_path).stem
        refs = re.findall(r"\{\{\s*ref\(\s*['\"]([^'\"]+)['\"]\s*\)\s*\}\}", cleaned)
        sources = re.findall(r"\{\{\s*source\(\s*['\"]([^'\"]+)['\"]\s*,\s*['\"]([^'\"]+)['\"]\s*\)\s*\}\}", cleaned)
        if refs or sources or "/models/" in f"/{rel_path.lower()}":
            result.entities.append(
                ParsedEntity(
                    entity_type="pipeline",
                    name=model_stem,
                    qualified_name=rel_path,
                    file_path=rel_path,
                    start_line=1,
                    end_line=max(1, len(lines)),
                    language="sql",
                    signature=f"SQL/dbt model: {model_stem}",
                    metadata={"upstream_refs": refs, "upstream_sources": [f"{a}.{b}" for a, b in sources]},
                )
            )
            for r_ref in refs:
                result.relationships.append(
                    ParsedRelationship(
                        source_name=model_stem,
                        target_name=r_ref,
                        relationship_type="calls",
                        is_inferred=False,
                        evidence_file=rel_path,
                        evidence_line=1,
                        evidence_snippet=f"ref('{r_ref}')",
                    )
                )
        for idx, line in enumerate(lines, start=1):
            cm = re.match(r"^\s*CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?[`\"']?([A-Za-z0-9_.]+)[`\"']?", line, re.I)
            if cm:
                result.entities.append(
                    ParsedEntity(
                        entity_type="model",
                        name=cm.group(1),
                        qualified_name=f"{rel_path}.{cm.group(1)}",
                        file_path=rel_path,
                        start_line=idx,
                        end_line=min(len(lines), idx + 10),
                        language="sql",
                        signature=line.strip()[:220],
                        metadata={"classification": "domain_entity"},
                    )
                )

    # Extract regex-confirmed HTTP endpoints for non-Python frameworks (Express, Spring, Go, Next.js)
    if language != "python":
        for idx, line in enumerate(lines, start=1):
            for pat, fw in ENDPOINT_PATTERNS:
                m = pat.search(line)
                if m:
                    method = m.group(1).upper()
                    route = m.group(2) if m.lastindex and m.lastindex >= 2 else rel_path
                    result.entities.append(
                        ParsedEntity(
                            entity_type="endpoint",
                            name=f"{method} {route}",
                            qualified_name=f"{rel_path}:{method}:{route}",
                            file_path=rel_path,
                            start_line=idx,
                            end_line=min(len(lines), idx + 10),
                            language=language,
                            signature=line.strip()[:220],
                            metadata={"http_method": method, "route_path": route, "framework": fw},
                        )
                    )
                    break

    # Extract event producers & consumers
    for idx, line in enumerate(lines, start=1):
        for pat in EVENT_PRODUCE_PATTERNS:
            m = pat.search(line)
            if m:
                topic = m.group(1)
                if len(topic) < 80 and not topic.startswith(("http", "/")):
                    result.entities.append(
                        ParsedEntity(
                            entity_type="event_producer",
                            name=f"produce:{topic}",
                            qualified_name=f"{rel_path}:produce:{topic}",
                            file_path=rel_path,
                            start_line=idx,
                            end_line=idx,
                            language=language,
                            signature=line.strip()[:200],
                            metadata={"topic": topic},
                        )
                    )
                    result.relationships.append(
                        ParsedRelationship(
                            source_name=Path(rel_path).stem,
                            target_name=topic,
                            relationship_type="produces_event",
                            is_inferred=True,
                            confidence=0.8,
                            evidence_file=rel_path,
                            evidence_line=idx,
                            evidence_snippet=line.strip()[:180],
                        )
                    )
        for pat in EVENT_CONSUME_PATTERNS:
            m = pat.search(line)
            if m and m.lastindex:
                topic = m.group(1)
                result.entities.append(
                    ParsedEntity(
                        entity_type="event_consumer",
                        name=f"consume:{topic}",
                        qualified_name=f"{rel_path}:consume:{topic}",
                        file_path=rel_path,
                        start_line=idx,
                        end_line=idx,
                        language=language,
                        signature=line.strip()[:200],
                        metadata={"topic": topic},
                    )
                )
                result.relationships.append(
                    ParsedRelationship(
                        source_name=Path(rel_path).stem,
                        target_name=topic,
                        relationship_type="consumes_event",
                        is_inferred=True,
                        confidence=0.8,
                        evidence_file=rel_path,
                        evidence_line=idx,
                        evidence_snippet=line.strip()[:180],
                    )
                )

    # Detect external integrations from imports
    imp_blob = " ".join(result.imports).lower()
    seen_int: set[str] = set()
    for token, (label, role) in EXTERNAL_INTEGRATION_SIGNATURES.items():
        if re.search(rf"\b{re.escape(token)}\b", imp_blob) and label not in seen_int:
            seen_int.add(label)
            result.integrations.append(f"{label} ({role})")

    result.design_patterns = _detect_design_patterns(cleaned, result.entities)
    result.resilience_signals = _detect_resilience_signals(cleaned)
    return result


def detect_cross_repository_relationships(
    repo_summaries: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Identify cross-repository dependencies and service communication across an org or local workspace."""
    relationships: list[dict[str, Any]] = []
    repo_by_norm: dict[str, dict[str, Any]] = {}
    for r in repo_summaries:
        norm = re.sub(r"[^a-z0-9]", "", r["name"].lower())
        repo_by_norm[norm] = r
        repo_by_norm[r["name"].lower()] = r

    for src in repo_summaries:
        src_imports = " ".join(src.get("imports", [])).lower()
        src_urls = " ".join(src.get("http_targets", [])).lower()
        src_topics = set(src.get("produced_topics", []))

        for dst in repo_summaries:
            if src["id"] == dst["id"]:
                continue
            dst_name = dst["name"].lower()
            dst_norm = re.sub(r"[^a-z0-9]", "", dst_name)
            dst_under = dst_name.replace("-", "_")

            # 1. Explicit shared library / package import
            if (len(dst_name) >= 4) and (dst_name in src_imports or dst_under in src_imports):
                relationships.append(
                    {
                        "source_repo_id": src["id"],
                        "target_repo_id": dst["id"],
                        "source_name": src["name"],
                        "target_name": dst["name"],
                        "relationship_type": "repo_depends_on",
                        "is_inferred": False,
                        "confidence": 0.92,
                        "evidence_snippet": f"{src['name']} imports package/module matching '{dst['name']}'.",
                    }
                )
            # 2. Service-to-service HTTP reference
            elif len(dst_name) >= 4 and (dst_name in src_urls or dst_norm in src_urls):
                relationships.append(
                    {
                        "source_repo_id": src["id"],
                        "target_repo_id": dst["id"],
                        "source_name": src["name"],
                        "target_name": dst["name"],
                        "relationship_type": "service_communicates",
                        "is_inferred": True,
                        "confidence": 0.78,
                        "evidence_snippet": f"{src['name']} references service URL/host matching '{dst['name']}'.",
                    }
                )
            # 3. Event-driven communication (producer -> consumer topic match)
            shared_topics = src_topics.intersection(set(dst.get("consumed_topics", [])))
            for topic in shared_topics:
                relationships.append(
                    {
                        "source_repo_id": src["id"],
                        "target_repo_id": dst["id"],
                        "source_name": src["name"],
                        "target_name": dst["name"],
                        "relationship_type": "service_communicates",
                        "is_inferred": True,
                        "confidence": 0.85,
                        "evidence_snippet": f"{src['name']} produces event '{topic}' consumed by {dst['name']}.",
                    }
                )

    return relationships

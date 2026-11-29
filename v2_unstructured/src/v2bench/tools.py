"""Arm-specific prompts, tool schemas, and tool executors for the 6-arm v2 unstructured bench."""

from __future__ import annotations

import base64
import json
import random
import re
import threading
import time
from pathlib import Path
from typing import Any

from openai import (
    APIConnectionError,
    APITimeoutError,
    InternalServerError,
    OpenAI,
    RateLimitError,
)

from v2bench.owl_engine import OntologyV2Engine
from v2bench.rag_index import HybridRagRetriever, extract_docx_text, extract_pdf_text, simulated_plain_ocr_for_png

ARMS = (
    "naive_rag",
    "rag_owl_auto_kg",
    "agentic_files",
    "readme_index",
    "owl_auto_kg",
    "owl_gold_kg",
)


def _schema_rag_search() -> dict[str, Any]:
    return {
        "type": "function",
        "function": {
            "name": "rag_search",
            "description": "Search indexed enterprise document chunks (PDF, DOCX, and plain-OCR text) via hybrid BM25 + identifier match.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Search keywords, entity names, codes, SKUs, or document topics."},
                    "top_k": {"type": "integer", "description": "Number of chunks to return (default 6, max 12).", "default": 6},
                },
                "required": ["query"],
            },
        },
    }


def _schema_file_tools() -> list[dict[str, Any]]:
    return [
        {
            "type": "function",
            "function": {
                "name": "list_files",
                "description": "List files in the enterprise corpus (`pdfs/`, `docx/`, `images/`), optionally filtered by folder or substring.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "folder": {"type": "string", "enum": ["all", "pdfs", "docx", "images"], "default": "all"},
                        "pattern": {"type": "string", "description": "Optional case-insensitive filename substring filter."},
                    },
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "grep_text",
                "description": "Search across all PDF and DOCX text files for a keyword or regex pattern, returning matching filenames and snippets.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "pattern": {"type": "string", "description": "Case-insensitive text or regex pattern."},
                    },
                    "required": ["pattern"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "read_document",
                "description": "Read full extracted text of a PDF (`pdfs/...`) or DOCX (`docx/...`) file.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "path": {"type": "string", "description": "Relative file path such as 'pdfs/DOC_2025_001.pdf' or 'docx/REC_2026_020.docx'."},
                    },
                    "required": ["path"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "inspect_image",
                "description": "Visually inspect a PNG image (`images/...`) such as org charts, stamped waiver scans, BOM screenshots, charts, or scanned invoices/credit memos.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "path": {"type": "string", "description": "Relative PNG path such as 'images/SCAN_001.png'."},
                        "question": {"type": "string", "description": "Specific visual question about boxes/arrows, red stamps, chart bars, dual-use flags, or invoice figures."},
                    },
                    "required": ["path", "question"],
                },
            },
        },
    ]


def _schema_owl_tools() -> list[dict[str, Any]]:
    return [
        {
            "type": "function",
            "function": {
                "name": "owl_list_class_members",
                "description": "Query the OWL 2 RL knowledge graph for subclasses and all inferred members of a class (e.g., SanctionedOrg, SanctionedVendor, SanctionedCustomer, QualityHoldVendor, ControlledProduct, PORequest).",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "class_name": {"type": "string"},
                    },
                    "required": ["class_name"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "owl_entity_profile",
                "description": "Lookup an organization, product, contract, certificate, voucher, or PO by ID, legal name, alias, or former name in the OWL 2 RL graph.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "entity_ref": {"type": "string"},
                    },
                    "required": ["entity_ref"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "owl_sparql_query",
                "description": "Run a read-only SPARQL SELECT query against the OWL 2 RL materialized RDF graph (prefix `:` is bound automatically).",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "query": {"type": "string"},
                    },
                    "required": ["query"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "owl_validate_po_shacl",
                "description": "Run deterministic SHACL compliance validation (`R20`–`R26`) on a PO request (e.g., 'PO_U01') over the OWL 2 RL inferred graph.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "po_id": {"type": "string"},
                    },
                    "required": ["po_id"],
                },
            },
        },
    ]


def _schema_submit() -> dict[str, Any]:
    return {
        "type": "function",
        "function": {
            "name": "submit_final_answer",
            "description": "Submit your final verified answer and exact supporting source file paths.",
            "parameters": {
                "type": "object",
                "properties": {
                    "answer": {
                        "description": "Exact answer matching requested type: number, string, array of strings (for lists/sets), or object {'decision': 'APPROVE'|'ESCALATE'|'REJECT', 'violated_rules': [...] } for policy compliance.",
                    },
                    "citations": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Relative paths of the exact files used as evidence (e.g. ['docx/REC_2026_020.docx', 'images/SCAN_001.png']).",
                    },
                },
                "required": ["answer", "citations"],
            },
        },
    }


def get_tool_schemas(arm: str) -> list[dict[str, Any]]:
    if arm == "naive_rag":
        return [_schema_rag_search(), _schema_submit()]
    if arm == "rag_owl_auto_kg":
        return [_schema_rag_search(), *_schema_owl_tools(), _schema_submit()]
    if arm in ("agentic_files", "readme_index"):
        return [*_schema_file_tools(), _schema_submit()]
    if arm in ("owl_auto_kg", "owl_gold_kg"):
        return [*_schema_file_tools(), *_schema_owl_tools(), _schema_submit()]
    raise ValueError(f"Unknown arm: {arm}")


def build_system_prompt(arm: str, semantics_dir: Path) -> str:
    base = """You are an enterprise information analyst and compliance agent for Meridian Industrial & MedTech Corp.
Your job is to answer questions accurately from Meridian's 180-file opaque DMS corporate repository (75 PDFs `DOC_*`, 75 Word docs `REC_*`, and 30 PNG scans `SCAN_*`).

### Critical Answer & Citation Rules
1. Never guess numbers, entity names, or compliance rules. Verify with your tools first.
2. When ready, call `submit_final_answer(answer=..., citations=[...])`:
   - Numeric questions: pass a pure JSON number (e.g. `500000`).
   - String / Yes-No questions: pass the exact string requested (e.g. `"YES"`, `"VOID"`, `"StarSea Holdings Ltd."`).
   - List/set questions: pass a JSON array of strings (e.g. `["SKU-101", "SKU-102"]`).
   - Full PO compliance evaluation questions: pass `{"decision": "APPROVE" | "ESCALATE" | "REJECT", "violated_rules": ["R20", ...]}` (use `[]` if approved).
   - Always include relative source file paths (e.g. `"pdfs/DOC_2026_026.pdf"`) in `citations`.
"""
    if arm == "naive_rag":
        return (
            f"{base}\n"
            "### Tools Available\n"
            "You have `rag_search(query, top_k)` over indexed text chunks extracted from PDFs, DOCX files, and flat OCR of images.\n"
        )

    if arm == "rag_owl_auto_kg":
        ont_text = (semantics_dir / "ontology.ttl").read_text(encoding="utf-8")
        return (
            f"{base}\n"
            "### Tools Available\n"
            "You have `rag_search(query, top_k)` PLUS 4 OWL 2 RL + SHACL Knowledge Graph tools (`owl_list_class_members`, `owl_entity_profile`, `owl_sparql_query`, `owl_validate_po_shacl`) backed by an automatically extracted enterprise knowledge graph.\n"
            "Note: automated extraction can miss edge cases—cross-check with `rag_search` when needed.\n\n"
            f"## Ontology Reference (`ontology.ttl`)\n```turtle\n{ont_text}\n```\n"
        )

    if arm == "agentic_files":
        return (
            f"{base}\n"
            "### Tools Available\n"
            "Explore the corpus directly using `list_files`, `grep_text`, `read_document` (PDF/DOCX), and `inspect_image` (native multimodal vision on PNGs).\n"
        )

    if arm == "readme_index":
        readme_text = (semantics_dir / "CORPUS_README.md").read_text(encoding="utf-8")
        return (
            f"{base}\n"
            "### Tools Available\n"
            "Use `list_files`, `grep_text`, `read_document` (PDF/DOCX), and `inspect_image` (PNG vision) guided by the enterprise guide below.\n\n"
            f"## Enterprise Corpus Guide (`CORPUS_README.md`)\n\n{readme_text}\n"
        )

    ont_text = (semantics_dir / "ontology.ttl").read_text(encoding="utf-8")
    kg_label = "automatically extracted OWL/SHACL KG (`kg_auto.ttl`)" if arm == "owl_auto_kg" else "verified Gold OWL/SHACL KG (`kg_gold.ttl`)"
    return (
        f"{base}\n"
        f"### File, Vision & OWL 2 RL Reasoning Tools ({kg_label})\n"
        "You have `list_files`, `grep_text`, `read_document`, `inspect_image`, PLUS 4 OWL 2 RL + SHACL tools (`owl_list_class_members`, `owl_entity_profile`, `owl_sparql_query`, `owl_validate_po_shacl`).\n"
        "Combine KG inferences/SHACL checks with source document verification so both answers and `citations` are exact.\n\n"
        f"## Enterprise Ontology (`ontology.ttl`)\n```turtle\n{ont_text}\n```\n"
    )


class V2ToolExecutor:
    """Executes tool calls cleanly across all 6 experimental arms."""

    def __init__(
        self,
        arm: str,
        corpus_dir: Path,
        rag: HybridRagRetriever | None,
        owl_engine: OntologyV2Engine | None,
        owl_lock: threading.Lock | None,
        vision_client: OpenAI | None = None,
        vision_model: str = "deepseek-v4.1-flash",
    ) -> None:
        self.arm = arm
        self.corpus_dir = Path(corpus_dir)
        self.rag = rag
        self.owl_engine = owl_engine
        self.owl_lock = owl_lock
        self.vision_client = vision_client
        self.vision_model = vision_model
        self.vision_prompt_tokens = 0
        self.vision_completion_tokens = 0
        self.vision_total_tokens = 0

        self._doc_cache: dict[str, str] = {}

    def _safe_path(self, rel: str) -> Path:
        clean = rel.strip().lstrip("/").replace("\\", "/")
        if not ("/" in clean):
            if clean.lower().endswith(".pdf"):
                clean = f"pdfs/{clean}"
            elif clean.lower().endswith(".docx"):
                clean = f"docx/{clean}"
            elif clean.lower().endswith(".png"):
                clean = f"images/{clean}"
        target = (self.corpus_dir / clean).resolve()
        if not str(target).startswith(str(self.corpus_dir.resolve())):
            raise ValueError("Access outside corpus directory forbidden.")
        return target

    def _load_doc_text(self, rel: str) -> str:
        if rel not in self._doc_cache:
            p = self._safe_path(rel)
            if p.suffix.lower() == ".pdf":
                self._doc_cache[rel] = extract_pdf_text(p)
            elif p.suffix.lower() == ".docx":
                self._doc_cache[rel] = extract_docx_text(p)
            else:
                raise ValueError(f"Unsupported text format for read_document: {rel}. Use inspect_image for PNG files.")
        return self._doc_cache[rel]

    def execute(self, fn_name: str, args: dict[str, Any]) -> tuple[str, Any | None]:
        try:
            if fn_name == "submit_final_answer":
                return json.dumps({"status": "submitted"}), {
                    "answer": args.get("answer"),
                    "citations": args.get("citations", []),
                }

            if fn_name == "rag_search":
                assert self.rag is not None
                q = str(args.get("query", ""))
                k = min(12, max(1, int(args.get("top_k", 6) or 6)))
                return json.dumps({"results": self.rag.search(q, top_k=k)}, ensure_ascii=False), None

            if fn_name == "list_files":
                folder = str(args.get("folder", "all")).lower()
                pat = str(args.get("pattern", "")).lower()
                subfolders = ["pdfs", "docx", "images"] if folder == "all" else [folder]
                found: list[str] = []
                for sf in subfolders:
                    d = self.corpus_dir / sf
                    if d.exists():
                        for p in sorted(d.iterdir()):
                            if p.is_file():
                                rel = f"{sf}/{p.name}"
                                if not pat or pat in rel.lower():
                                    found.append(rel)
                return json.dumps({"count": len(found), "files": found}), None

            if fn_name == "grep_text":
                pat = str(args.get("pattern", "")).strip()
                rx = re.compile(pat, re.IGNORECASE)
                matches: list[dict[str, Any]] = []
                for sf in ("pdfs", "docx"):
                    for p in sorted((self.corpus_dir / sf).iterdir()):
                        if not p.is_file():
                            continue
                        rel = f"{sf}/{p.name}"
                        txt = self._load_doc_text(rel)
                        m = rx.search(txt)
                        if m:
                            s = max(0, m.start() - 100)
                            e = min(len(txt), m.end() + 180)
                            matches.append({"file": rel, "snippet": txt[s:e].replace("\n", " ")})
                return json.dumps(
                    {"matches": matches[:25], "total_matching_files": len(matches), "truncated": len(matches) > 25},
                    ensure_ascii=False,
                ), None

            if fn_name == "read_document":
                rel = str(args.get("path", ""))
                txt = self._load_doc_text(rel)
                return json.dumps({"file": rel, "content": txt}, ensure_ascii=False), None

            if fn_name == "inspect_image":
                rel = str(args.get("path", ""))
                question = str(args.get("question", "Describe all text, charts, stamps, and arrows in this image."))
                img_path = self._safe_path(rel)
                if not img_path.exists():
                    return json.dumps({"error": f"Image not found: {rel}"}), None

                if self.vision_client is None:
                    # Offline deterministic fallback when running --mock tests
                    return json.dumps({"file": rel, "vision_analysis": simulated_plain_ocr_for_png(img_path.name)}), None

                b64 = base64.b64encode(img_path.read_bytes()).decode("ascii")
                resp = None
                for attempt in range(3):
                    try:
                        resp = self.vision_client.chat.completions.create(
                            model=self.vision_model,
                            messages=[
                                {
                                    "role": "user",
                                    "content": [
                                        {"type": "text", "text": f"Inspect this enterprise document image (`{img_path.name}`) and answer precisely: {question}"},
                                        {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}},
                                    ],
                                }
                            ],
                            temperature=0.0,
                        )
                        break
                    except (RateLimitError, APIConnectionError, APITimeoutError, InternalServerError):
                        if attempt == 2:
                            raise
                        time.sleep((2.0 ** (attempt + 1)) + random.uniform(0.1, 0.8))
                assert resp is not None
                u = getattr(resp, "usage", None)
                if u is not None:
                    pt = int(getattr(u, "prompt_tokens", 0) or 0)
                    ct = int(getattr(u, "completion_tokens", 0) or 0)
                    tt = int(getattr(u, "total_tokens", 0) or (pt + ct))
                    self.vision_prompt_tokens += pt
                    self.vision_completion_tokens += ct
                    self.vision_total_tokens += tt
                ans = resp.choices[0].message.content or ""
                return json.dumps({"file": rel, "vision_analysis": ans}, ensure_ascii=False), None

            # OWL / SHACL Tools
            if self.owl_engine is None:
                return json.dumps({"error": f"Tool {fn_name} not available in arm {self.arm}."}), None

            def _locked(call):
                if self.owl_lock is not None:
                    with self.owl_lock:
                        return call()
                return call()

            if fn_name == "owl_list_class_members":
                res = _locked(lambda: self.owl_engine.list_class_members(str(args.get("class_name", ""))))
                return json.dumps(res, ensure_ascii=False), None
            if fn_name == "owl_entity_profile":
                res = _locked(lambda: self.owl_engine.get_entity_profile(str(args.get("entity_ref", ""))))
                return json.dumps(res, ensure_ascii=False), None
            if fn_name == "owl_sparql_query":
                res = _locked(lambda: self.owl_engine.run_sparql(str(args.get("query", ""))))
                return json.dumps(res, ensure_ascii=False), None
            if fn_name == "owl_validate_po_shacl":
                res = _locked(lambda: self.owl_engine.validate_po_shacl(str(args.get("po_id", ""))))
                return json.dumps(res, ensure_ascii=False), None

            return json.dumps({"error": f"Unknown tool: {fn_name}"}), None
        except Exception as exc:
            return json.dumps({"error": str(exc)}), None

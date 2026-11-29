"""Live LLM OWL-guided KG extraction pipeline over all 55 PDF, DOCX, and PNG files."""

from __future__ import annotations

import base64
import concurrent.futures
import json
import os
import random
import re
import threading
import time
from pathlib import Path
from typing import Any

from openai import (
    APIConnectionError,
    APITimeoutError,
    DefaultHttpxClient,
    InternalServerError,
    OpenAI,
    RateLimitError,
)
from rdflib import Graph, Literal, Namespace, URIRef
from rdflib.namespace import RDF, XSD

from v2bench.owl_engine import ONT, compute_kg_extraction_metrics
from v2bench.rag_index import extract_docx_text, extract_pdf_text

def _norm_id(raw: str) -> str:
    return re.sub(r"[^A-Za-z0-9_]", "_", str(raw).strip())


def _canonical_org_id(raw: str) -> str:
    clean = re.sub(r"[^A-Za-z0-9_]", "_", raw.strip())
    return clean


EXTRACTION_PROMPT = """You are an Enterprise Ontology Knowledge Graph Extractor.
Extract facts ONLY from the provided file strictly matching the Meridian v2 OWL Ontology schema below.
Return ONLY valid JSON with these optional lists:
{
  "organizations": [{"id": "V_SS_L4", "legal_name": "...", "role": "vendor|customer", "local_status": "A|H|B", "directly_sanctioned": false, "intercompany": false, "parent_id": null, "aliases": [], "former_names": []}],
  "products": [{"sku": "SKU-102", "name": "...", "category": "CryogenicValve|MedicalDevice|ActiveMedicalDevice|ImplantableDevice|NuclearSource|HazmatItem|IndustrialController|StandardPart", "dual_use": true, "air_forbidden": false, "required_cert": "ISO-9001|ISO-13485|null"}],
  "contracts": [{"contract_id": "CTR-01", "entity_id": "V_SS_L4", "payment_days": 45, "annual_cap": 300000, "discount_pct": 4.0}],
  "amendments": [{"amendment_id": "AMD_CTR_01", "contract_id": "CTR-01", "entity_id": "V_SS_L4", "payment_days": 60, "annual_cap": 220000, "discount_pct": 6.5}],
  "certificates": [{"cert_id": "CERT-03", "vendor_id": "V_NG_L2", "standard": "ISO-9001", "status": "VALID|EXPIRED"}],
  "vouchers": [{"doc_id": "CM-2001", "entity_ref": "RK-SZ", "gross_amount": 0, "credit_amount": 18500}],
  "po_requests": [{"po_id": "PO_U01", "vendor_ref": "RK-SZ", "sku": "SKU-103", "amount": 15000, "shipping_mode": "SEA", "has_valid_cap_waiver": false, "waiver_cap_ceiling": 0}]
}
Use standard entity IDs (e.g. V_SS_ROOT, V_SS_L2, V_SS_L3, V_SS_L4, V_SS_L5, V_AP_ROOT, V_AP_L2, V_AP_L3, V_AP_L4, V_NG_ROOT, V_NG_L2, V_NG_L2B, V_CR_ROOT, V_CR_L2, V_CR_L3, C_OR_ROOT, C_OR_L2, C_OR_L3, C_OR_L4, C_MN_ROOT, C_MN_L2, C_MN_L3, C_SFS_01, C_HRC_INT) whenever printed or clearly known; otherwise emit a descriptive underscore ID.
Ignore unsigned DRAFT documents, CANCELLED/DUPLICATE vouchers, archived 2024/2025 POs/charts/certs, and non-binding LOI/RFC proposals; if a document is purely routine filler or an unrelated lookalike entity, return {}.
Keep internal reasoning brief and output valid JSON only.
"""


def _parse_json(text: str) -> dict[str, Any] | None:
    s = text.strip()
    if "```" in s:
        for block in s.split("```"):
            b = block.strip()
            if b.startswith("json"):
                b = b[4:].strip()
            if b.startswith("{"):
                try:
                    obj = json.loads(b)
                    if isinstance(obj, dict):
                        return obj
                except Exception:
                    pass
    try:
        obj = json.loads(s)
        if isinstance(obj, dict):
            return obj
    except Exception:
        m = re.search(r"\{.*\}", s, flags=re.S)
        if m:
            try:
                obj = json.loads(m.group(0))
                if isinstance(obj, dict):
                    return obj
            except Exception:
                pass
    return None


def extract_auto_kg(
    corpus_dir: Path,
    ontology_path: Path,
    gold_ttl_path: Path,
    auto_ttl_path: Path,
    metrics_path: Path,
    api_key: str,
    base_url: str | None,
    model: str,
    concurrency: int = 6,
) -> dict[str, Any]:
    corpus_dir = Path(corpus_dir)
    ont_excerpt = Path(ontology_path).read_text(encoding="utf-8")

    files: list[tuple[str, Path, str]] = []
    for p in sorted((corpus_dir / "pdfs").glob("*.pdf")):
        files.append(("pdf", p, f"pdfs/{p.name}"))
    for p in sorted((corpus_dir / "docx").glob("*.docx")):
        files.append(("docx", p, f"docx/{p.name}"))
    for p in sorted((corpus_dir / "images").glob("*.png")):
        files.append(("png", p, f"images/{p.name}"))

    has_socks = any("socks" in os.environ.get(v, "").lower() for v in ("ALL_PROXY", "all_proxy", "HTTP_PROXY", "http_proxy", "HTTPS_PROXY", "https_proxy"))
    http_client = DefaultHttpxClient(trust_env=False, timeout=120.0) if has_socks else None
    client = OpenAI(api_key=api_key, base_url=base_url, timeout=120.0, http_client=http_client)
    lock = threading.Lock()
    stats = {
        "files_processed": 0,
        "empty_filtered_docs": 0,
        "parse_failures": 0,
        "prompt_tokens": 0,
        "completion_tokens": 0,
        "total_tokens": 0,
    }
    extracted_records: list[tuple[str, dict[str, Any]]] = []
    t0 = time.perf_counter()

    def worker(item: tuple[str, Path, str]) -> tuple[str, dict[str, Any] | None, dict[str, int]]:
        ftype, fpath, rel = item
        content_parts: list[dict[str, Any]] = [
            {
                "type": "text",
                "text": f"Target Ontology:\n```turtle\n{ont_excerpt}\n```\n\nFile Path: {rel}\n{EXTRACTION_PROMPT}",
            }
        ]
        if ftype == "pdf":
            txt = extract_pdf_text(fpath)
            content_parts.append({"type": "text", "text": f"Document Text:\n{txt}"})
        elif ftype == "docx":
            txt = extract_docx_text(fpath)
            content_parts.append({"type": "text", "text": f"Document Text:\n{txt}"})
        else:
            b64 = base64.b64encode(fpath.read_bytes()).decode("ascii")
            content_parts.append({"type": "text", "text": "Inspect the attached corporate image carefully (all arrows, red stamps, numbers, text):"})
            content_parts.append({"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}})

        resp = None
        for attempt in range(4):
            try:
                resp = client.chat.completions.create(
                    model=model,
                    messages=[{"role": "user", "content": content_parts}],
                    temperature=0.0,
                )
                break
            except (RateLimitError, APIConnectionError, APITimeoutError, InternalServerError):
                if attempt == 3:
                    raise
                time.sleep((2.0 ** (attempt + 1)) + random.uniform(0.1, 0.8))
        assert resp is not None
        u = getattr(resp, "usage", None)
        tok = {
            "prompt": int(getattr(u, "prompt_tokens", 0) or 0) if u else 0,
            "completion": int(getattr(u, "completion_tokens", 0) or 0) if u else 0,
            "total": int(getattr(u, "total_tokens", 0) or 0) if u else 0,
        }
        raw = resp.choices[0].message.content or ""
        parsed = _parse_json(raw)
        return rel, parsed, tok

    with concurrent.futures.ThreadPoolExecutor(max_workers=concurrency) as pool:
        for rel, parsed, tok in pool.map(worker, files):
            with lock:
                stats["files_processed"] += 1
                stats["prompt_tokens"] += tok["prompt"]
                stats["completion_tokens"] += tok["completion"]
                stats["total_tokens"] += tok["total"]
                if parsed is None:
                    stats["parse_failures"] += 1
                    extracted_records.append((rel, {}))
                else:
                    if not any(parsed.values()):
                        stats["empty_filtered_docs"] += 1
                    extracted_records.append((rel, parsed))

    # Materialize extracted records into RDF Turtle without manual patching
    g = Graph()
    g.bind("", ONT)
    alias_lookup: dict[str, URIRef] = {}

    # Pass 1: two-stage organization clustering & alias unification across all files
    org_records: list[dict[str, Any]] = []
    for _rel, rec in extracted_records:
        for org in rec.get("organizations") or []:
            if isinstance(org, dict) and (org.get("id") or org.get("legal_name")):
                org_records.append(org)

    parent_idx = list(range(len(org_records)))

    def _uf_find(x: int) -> int:
        while parent_idx[x] != x:
            parent_idx[x] = parent_idx[parent_idx[x]]
            x = parent_idx[x]
        return x

    def _uf_union(a: int, b: int) -> None:
        ra, rb = _uf_find(a), _uf_find(b)
        if ra != rb:
            parent_idx[rb] = ra

    def _org_keys(org: dict[str, Any]) -> set[str]:
        keys: set[str] = set()
        raw_vals = [org.get("id"), org.get("legal_name")]
        raw_vals.extend(org.get("aliases") or [])
        raw_vals.extend(org.get("former_names") or [])
        for val in raw_vals:
            if not val:
                continue
            s = str(val).strip()
            if not s or s.upper() == "UNKNOWN_ORG":
                continue
            keys.add(s.lower())
            nk = _norm_id(s).strip("_").lower()
            if nk and nk != "unknown_org":
                keys.add(nk)
        return keys

    key_owner: dict[str, int] = {}
    for idx, org in enumerate(org_records):
        for k in _org_keys(org):
            if k in key_owner:
                _uf_union(key_owner[k], idx)
            else:
                key_owner[k] = idx

    clusters: dict[int, list[dict[str, Any]]] = {}
    for idx, org in enumerate(org_records):
        clusters.setdefault(_uf_find(idx), []).append(org)

    cluster_uri: dict[int, URIRef] = {}
    for root_idx, members in clusters.items():
        std_ids: list[str] = []
        fallback_ids: list[str] = []
        for m in members:
            cand = _canonical_org_id(str(m.get("id") or m.get("legal_name") or "UNKNOWN_ORG"))
            if not cand or cand.upper() == "UNKNOWN_ORG":
                continue
            if re.fullmatch(r"[VC]_[A-Z0-9_]+", cand):
                std_ids.append(cand)
            else:
                fallback_ids.append(cand)
        if std_ids:
            chosen_id = min(std_ids, key=lambda x: (len(x), x))
        elif fallback_ids:
            chosen_id = min(fallback_ids, key=lambda x: (len(x), x))
        else:
            continue
        u = ONT[chosen_id]
        cluster_uri[root_idx] = u
        alias_lookup[chosen_id.lower()] = u
        alias_lookup[chosen_id.strip("_").lower()] = u
        for m in members:
            for k in _org_keys(m):
                alias_lookup[k] = u

    def resolve_org_ref(ref: str | None) -> URIRef:
        if not ref:
            return ONT.UNKNOWN_ORG
        raw = str(ref).strip()
        for k in (raw.lower(), _norm_id(raw).strip("_").lower()):
            if k in alias_lookup:
                return alias_lookup[k]
        return ONT[_norm_id(raw)]

    for root_idx, members in clusters.items():
        u = cluster_uri.get(root_idx)
        if u is None:
            continue
        for org in members:
            role = str(org.get("role", "vendor")).lower()
            g.add((u, RDF.type, ONT.Customer if "cust" in role else ONT.Vendor))
            if org.get("intercompany"):
                g.add((u, RDF.type, ONT.IntercompanyOrg))
            ln = org.get("legal_name")
            if ln:
                g.add((u, ONT.legalName, Literal(str(ln), datatype=XSD.string)))
            if org.get("local_status"):
                g.add((u, ONT.localStatus, Literal(str(org["local_status"]), datatype=XSD.string)))
            if org.get("directly_sanctioned") is True:
                g.add((u, ONT.isDirectlySanctioned, Literal(True, datatype=XSD.boolean)))
            if org.get("parent_id"):
                pu = resolve_org_ref(str(org["parent_id"]))
                if pu != u and pu != ONT.UNKNOWN_ORG:
                    g.add((u, ONT.directParentOrg, pu))
            for al in org.get("aliases") or []:
                g.add((u, ONT.aliasName, Literal(str(al), datatype=XSD.string)))
            for fn in org.get("former_names") or []:
                g.add((u, ONT.formerName, Literal(str(fn), datatype=XSD.string)))

    # Pass 2: products, contracts, amendments, certs, vouchers, POs
    for rel, rec in extracted_records:
        for prod in rec.get("products") or []:
            sku = prod.get("sku")
            if not sku:
                continue
            pu = ONT[_norm_id(sku)]
            cat = _norm_id(prod.get("category") or "Product")
            g.add((pu, RDF.type, ONT[cat]))
            if prod.get("name"):
                g.add((pu, ONT.legalName, Literal(str(prod["name"]), datatype=XSD.string)))
            if prod.get("dual_use") is not None:
                g.add((pu, ONT.isDualUse, Literal(bool(prod["dual_use"]), datatype=XSD.boolean)))
            if prod.get("air_forbidden") is not None:
                g.add((pu, ONT.airForbidden, Literal(bool(prod["air_forbidden"]), datatype=XSD.boolean)))
            rc = prod.get("required_cert")
            if rc and str(rc).lower() not in ("null", "none", ""):
                g.add((pu, ONT.requiresCertStandard, Literal(str(rc), datatype=XSD.string)))

        for ctr in rec.get("contracts") or []:
            cid = ctr.get("contract_id")
            if not cid:
                continue
            cu = ONT[_norm_id(cid)]
            g.add((cu, RDF.type, ONT.Contract))
            g.add((cu, ONT.sourceFile, Literal(rel, datatype=XSD.string)))
            g.add((cu, ONT.forEntity, resolve_org_ref(ctr.get("entity_id"))))
            if ctr.get("payment_days") is not None:
                g.add((cu, ONT.effectivePaymentDays, Literal(int(ctr["payment_days"]), datatype=XSD.integer)))
            if ctr.get("annual_cap") is not None:
                g.add((cu, ONT.effectiveAnnualCap, Literal(float(ctr["annual_cap"]), datatype=XSD.decimal)))
            if ctr.get("discount_pct") is not None:
                g.add((cu, ONT.effectiveDiscountPct, Literal(float(ctr["discount_pct"]), datatype=XSD.decimal)))

        for amd in rec.get("amendments") or []:
            cid = amd.get("contract_id")
            aid = amd.get("amendment_id") or f"AMD_{cid}"
            au = ONT[_norm_id(aid)]
            g.add((au, RDF.type, ONT.Amendment))
            g.add((au, ONT.sourceFile, Literal(rel, datatype=XSD.string)))
            if cid:
                cu = ONT[_norm_id(cid)]
                g.add((au, ONT.supersedesDoc, cu))
                if amd.get("payment_days") is not None:
                    g.set((cu, ONT.effectivePaymentDays, Literal(int(amd["payment_days"]), datatype=XSD.integer)))
                if amd.get("annual_cap") is not None:
                    g.set((cu, ONT.effectiveAnnualCap, Literal(float(amd["annual_cap"]), datatype=XSD.decimal)))
                if amd.get("discount_pct") is not None:
                    g.set((cu, ONT.effectiveDiscountPct, Literal(float(amd["discount_pct"]), datatype=XSD.decimal)))

        for cert in rec.get("certificates") or []:
            zid = cert.get("cert_id")
            if not zid:
                continue
            zu = ONT[_norm_id(zid)]
            g.add((zu, RDF.type, ONT.Certificate))
            g.add((zu, ONT.sourceFile, Literal(rel, datatype=XSD.string)))
            if cert.get("standard"):
                g.add((zu, ONT.certStandard, Literal(str(cert["standard"]), datatype=XSD.string)))
            if cert.get("status"):
                g.add((zu, ONT.certStatus, Literal(str(cert["status"]).upper(), datatype=XSD.string)))
            if cert.get("vendor_id"):
                g.add((resolve_org_ref(cert["vendor_id"]), ONT.hasCertificate, zu))

        for v in rec.get("vouchers") or []:
            did = v.get("doc_id")
            if not did:
                continue
            iu = ONT[_norm_id(did)]
            g.add((iu, RDF.type, ONT.InvoiceVoucher))
            g.add((iu, ONT.sourceFile, Literal(rel, datatype=XSD.string)))
            g.add((iu, ONT.forEntity, resolve_org_ref(v.get("entity_ref"))))
            g.add((iu, ONT.grossAmount, Literal(float(v.get("gross_amount") or 0), datatype=XSD.decimal)))
            g.add((iu, ONT.creditAmount, Literal(float(v.get("credit_amount") or 0), datatype=XSD.decimal)))

        for po in rec.get("po_requests") or []:
            pid = po.get("po_id")
            if not pid:
                continue
            pou = ONT[_norm_id(pid)]
            g.add((pou, RDF.type, ONT.PORequest))
            g.add((pou, ONT.sourceFile, Literal(rel, datatype=XSD.string)))
            g.add((pou, ONT.forVendor, resolve_org_ref(po.get("vendor_ref"))))
            if po.get("sku"):
                g.add((pou, ONT.forProduct, ONT[_norm_id(str(po["sku"]))]))
            if po.get("amount") is not None:
                g.add((pou, ONT.poAmount, Literal(float(po["amount"]), datatype=XSD.decimal)))
            if po.get("shipping_mode"):
                g.add((pou, ONT.shippingMode, Literal(str(po["shipping_mode"]), datatype=XSD.string)))
            if po.get("has_valid_cap_waiver") is not None:
                g.add((pou, ONT.hasValidCapWaiver, Literal(bool(po["has_valid_cap_waiver"]), datatype=XSD.boolean)))
            if po.get("waiver_cap_ceiling"):
                g.add((pou, ONT.waiverCapCeiling, Literal(float(po["waiver_cap_ceiling"]), datatype=XSD.decimal)))

    auto_ttl_path.parent.mkdir(parents=True, exist_ok=True)
    g.serialize(destination=str(auto_ttl_path), format="turtle")
    elapsed_s = round(time.perf_counter() - t0, 2)

    fidelity = compute_kg_extraction_metrics(gold_ttl_path, auto_ttl_path) if gold_ttl_path.exists() else {}
    summary = {
        "model": model,
        "build_latency_sec": elapsed_s,
        **stats,
        "fidelity_vs_gold": fidelity,
    }
    metrics_path.parent.mkdir(parents=True, exist_ok=True)
    metrics_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary

"""OWL 2 RL + SHACL knowledge graph engine and Gold KG builder for v2 Unstructured Bench."""

from __future__ import annotations

import json
import re
import time
from decimal import Decimal
from pathlib import Path
from typing import Any

import owlrl
import pyshacl
from rdflib import Graph, Literal, Namespace, URIRef
from rdflib.namespace import OWL, RDF, RDFS, XSD

from v2bench.world_model import (
    CERTIFICATES,
    CONTRACTS,
    INVOICE_DOCS,
    ORGS,
    PO_REQUESTS,
    PRODUCTS,
)

ONT_NS = "http://meridian.example/v2/ont#"
ONT = Namespace(ONT_NS)
SH = Namespace("http://www.w3.org/ns/shacl#")

DEFAULT_PREFIXES = """PREFIX : <http://meridian.example/v2/ont#>
PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX owl: <http://www.w3.org/2002/07/owl#>
PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>
"""


def _local(node: Any) -> str:
    s = str(node)
    if s.startswith(ONT_NS):
        return s[len(ONT_NS):]
    if "#" in s:
        return s.rsplit("#", 1)[-1]
    if "/" in s:
        return s.rsplit("/", 1)[-1]
    return s


def _py(node: Any) -> Any:
    if isinstance(node, URIRef):
        return _local(node)
    if isinstance(node, Literal):
        v = node.toPython()
        if isinstance(v, Decimal):
            return float(v)
        if isinstance(v, (int, float, bool)):
            return v
        return str(v)
    return str(node)


def _norm_id(raw: str) -> str:
    return re.sub(r"[^A-Za-z0-9_]", "_", raw.strip())


def build_gold_kg_ttl(out_path: Path) -> dict[str, int]:
    """Emit the zero-error Gold ABox Turtle graph directly from world_model."""
    g = Graph()
    g.bind("", ONT)

    # Organizations & Parent Ownership Links
    for org in ORGS.values():
        u = ONT[org.entity_id]
        cls = ONT.Vendor if org.role == "vendor" else ONT.Customer
        g.add((u, RDF.type, cls))
        if org.is_intercompany:
            g.add((u, RDF.type, ONT.IntercompanyOrg))
        g.add((u, ONT.legalName, Literal(org.legal_name, datatype=XSD.string)))
        g.add((u, ONT.localStatus, Literal(org.local_status, datatype=XSD.string)))
        g.add((u, ONT.isDirectlySanctioned, Literal(org.direct_sanctioned, datatype=XSD.boolean)))
        for al in org.aliases:
            g.add((u, ONT.aliasName, Literal(al, datatype=XSD.string)))
        for fn in org.former_names:
            g.add((u, ONT.formerName, Literal(fn, datatype=XSD.string)))
        if org.parent_id:
            g.add((u, ONT.directParentOrg, ONT[org.parent_id]))

    # Products & Dual-Use flags
    for prod in PRODUCTS.values():
        pu = ONT[_norm_id(prod.sku)]
        g.add((pu, RDF.type, ONT[prod.category]))
        g.add((pu, ONT.legalName, Literal(prod.name, datatype=XSD.string)))
        g.add((pu, ONT.isDualUse, Literal(prod.dual_use, datatype=XSD.boolean)))
        g.add((pu, ONT.airForbidden, Literal(prod.air_forbidden, datatype=XSD.boolean)))
        if prod.required_cert:
            g.add((pu, ONT.requiresCertStandard, Literal(prod.required_cert, datatype=XSD.string)))

    # Contracts & Amendments
    for ctr in CONTRACTS.values():
        cu = ONT[_norm_id(ctr.contract_id)]
        g.add((cu, RDF.type, ONT.Contract))
        g.add((cu, ONT.sourceFile, Literal(ctr.pdf_file, datatype=XSD.string)))
        g.add((cu, ONT.forEntity, ONT[ctr.entity_id]))
        days = ctr.amended_payment_terms_days if ctr.amended_payment_terms_days is not None else ctr.payment_terms_days
        cap = ctr.amended_annual_cap if ctr.amended_annual_cap is not None else ctr.annual_cap
        disc = ctr.amended_discount_pct if ctr.amended_discount_pct is not None else ctr.discount_pct
        g.add((cu, ONT.effectivePaymentDays, Literal(days, datatype=XSD.integer)))
        g.add((cu, ONT.effectiveAnnualCap, Literal(cap, datatype=XSD.decimal)))
        g.add((cu, ONT.effectiveDiscountPct, Literal(disc, datatype=XSD.decimal)))
        if ctr.amendment_file:
            au = ONT[_norm_id(f"AMD_{ctr.contract_id}")]
            g.add((au, RDF.type, ONT.Amendment))
            g.add((au, ONT.sourceFile, Literal(ctr.amendment_file, datatype=XSD.string)))
            g.add((au, ONT.supersedesDoc, cu))

    # Certificates
    for cert in CERTIFICATES.values():
        zu = ONT[_norm_id(cert.cert_id)]
        g.add((zu, RDF.type, ONT.Certificate))
        g.add((zu, ONT.sourceFile, Literal(cert.pdf_file, datatype=XSD.string)))
        g.add((zu, ONT.certStandard, Literal(cert.standard, datatype=XSD.string)))
        g.add((zu, ONT.certStatus, Literal(cert.status, datatype=XSD.string)))
        g.add((ONT[cert.vendor_id], ONT.hasCertificate, zu))

    # Invoice / Credit Vouchers
    for inv in INVOICE_DOCS.values():
        iu = ONT[_norm_id(inv.doc_id)]
        g.add((iu, RDF.type, ONT.InvoiceVoucher))
        g.add((iu, ONT.sourceFile, Literal(inv.png_file, datatype=XSD.string)))
        g.add((iu, ONT.forEntity, ONT[inv.entity_id]))
        g.add((iu, ONT.grossAmount, Literal(inv.gross_amount, datatype=XSD.decimal)))
        g.add((iu, ONT.creditAmount, Literal(inv.credit_amount, datatype=XSD.decimal)))

    # PO Requests
    for po in PO_REQUESTS.values():
        pou = ONT[_norm_id(po.po_id)]
        g.add((pou, RDF.type, ONT.PORequest))
        g.add((pou, ONT.sourceFile, Literal(po.docx_file, datatype=XSD.string)))
        g.add((pou, ONT.forVendor, ONT[po.vendor_id]))
        g.add((pou, ONT.forProduct, ONT[_norm_id(po.sku)]))
        g.add((pou, ONT.poAmount, Literal(po.quantity * po.unit_price, datatype=XSD.decimal)))
        g.add((pou, ONT.shippingMode, Literal(po.shipping_mode, datatype=XSD.string)))
        g.add((pou, ONT.hasValidCapWaiver, Literal(po.has_valid_signed_waiver, datatype=XSD.boolean)))
        if po.has_valid_signed_waiver:
            g.add((pou, ONT.waiverCapCeiling, Literal(90000.0, datatype=XSD.decimal)))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    g.serialize(destination=str(out_path), format="turtle")
    return {"abox_triples": len(g)}


class OntologyV2Engine:
    """In-memory OWL 2 RL materialized KG + SHACL validator backed by either Gold or Auto ABox."""

    def __init__(self, abox_ttl_path: Path, ontology_path: Path, shapes_path: Path) -> None:
        self.abox_ttl_path = Path(abox_ttl_path)
        self.ontology_path = Path(ontology_path)
        self.shapes_path = Path(shapes_path)

        self.graph = Graph()
        self.graph.bind("", ONT)
        self.graph.parse(str(self.ontology_path), format="turtle")
        if self.abox_ttl_path.exists():
            self.graph.parse(str(self.abox_ttl_path), format="turtle")
        self.raw_triple_count = len(self.graph)

        t0 = time.perf_counter()
        owlrl.DeductiveClosure(owlrl.OWLRL_Semantics).expand(self.graph)
        self.reasoning_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        self.inferred_triple_count = len(self.graph)

        self.shapes_graph = Graph()
        self.shapes_graph.parse(str(self.shapes_path), format="turtle")
        self._shacl_results: Graph | None = None

    def _resolve_entity_uri(self, query: str) -> URIRef | None:
        q = query.strip()
        cand = ONT[_norm_id(q)]
        if (cand, None, None) in self.graph or (None, None, cand) in self.graph:
            return cand
        ql = q.lower()
        for prop in (ONT.legalName, ONT.aliasName, ONT.formerName):
            for s, _, o in self.graph.triples((None, prop, None)):
                if isinstance(s, URIRef) and str(o).strip().lower() == ql:
                    return s
        for prop in (ONT.legalName, ONT.aliasName, ONT.formerName):
            for s, _, o in self.graph.triples((None, prop, None)):
                if isinstance(s, URIRef) and ql in str(o).strip().lower():
                    return s
        return None

    def list_class_members(self, class_name: str) -> dict[str, Any]:
        cls = ONT[class_name.lstrip(":")]
        members = sorted(
            {
                _local(s)
                for s in self.graph.subjects(RDF.type, cls)
                if isinstance(s, URIRef)
            }
        )
        subclasses = sorted(
            {
                _local(s)
                for s in self.graph.subjects(RDFS.subClassOf, cls)
                if isinstance(s, URIRef) and str(s).startswith(ONT_NS)
            }
        )
        return {
            "class": _local(cls),
            "subclasses": subclasses,
            "member_count": len(members),
            "members": members,
        }

    def get_entity_profile(self, entity_ref: str) -> dict[str, Any]:
        uri = self._resolve_entity_uri(entity_ref)
        if uri is None:
            return {"error": f"Entity '{entity_ref}' not found in knowledge graph."}

        types = sorted(
            {
                _local(o)
                for o in self.graph.objects(uri, RDF.type)
                if isinstance(o, URIRef) and str(o).startswith(ONT_NS)
            }
        )
        props: dict[str, list[Any]] = {}
        for _, p, o in self.graph.triples((uri, None, None)):
            if not isinstance(p, URIRef) or not str(p).startswith(ONT_NS):
                continue
            pn = _local(p)
            props.setdefault(pn, []).append(_py(o))
        for k in props:
            props[k] = sorted(props[k], key=lambda v: str(v))
        return {
            "entity_id": _local(uri),
            "inferred_types": types,
            "properties": props,
        }

    def run_sparql(self, query: str) -> dict[str, Any]:
        q_norm = " ".join(query.strip().split()).upper()
        if any(kw in q_norm for kw in ("INSERT ", "DELETE ", "LOAD ", "DROP ", "CLEAR ", "CREATE ")):
            return {"error": "Write/update SPARQL queries are forbidden."}
        full_q = query if "PREFIX :" in query or "PREFIX rdf:" in query else f"{DEFAULT_PREFIXES}\n{query}"
        try:
            res = self.graph.query(full_q)
            cols = [str(v) for v in res.vars] if res.vars else []
            rows = [[_py(cell) for cell in row] for row in res]
            return {"columns": cols, "rows": rows[:100], "row_count": len(rows)}
        except Exception as exc:
            return {"error": f"SPARQL error: {exc}"}

    def validate_po_shacl(self, po_id: str) -> dict[str, Any]:
        uri = self._resolve_entity_uri(po_id)
        if uri is None:
            return {"error": f"PO entity '{po_id}' not found in knowledge graph."}

        if self._shacl_results is None:
            _, rg, _ = pyshacl.validate(
                self.graph,
                shacl_graph=self.shapes_graph,
                inference="none",
                abort_on_first=False,
                allow_infos=True,
                allow_warnings=True,
            )
            self._shacl_results = rg

        rule_map: dict[URIRef, str] = {}
        for shape, _, rid in self.shapes_graph.triples((None, ONT.ruleId, None)):
            rule_map[shape] = str(rid)

        hard: list[dict[str, str]] = []
        soft: list[dict[str, str]] = []
        for res_node in self._shacl_results.subjects(RDF.type, SH.ValidationResult):
            focus = self._shacl_results.value(res_node, SH.focusNode)
            if focus != uri:
                continue
            src_shape = self._shacl_results.value(res_node, SH.sourceShape)
            rid = rule_map.get(src_shape, "UNKNOWN")
            sev = self._shacl_results.value(res_node, SH.resultSeverity)
            msg = str(self._shacl_results.value(res_node, SH.resultMessage) or "")
            rec = {"rule_id": rid, "message": msg}
            if sev == SH.Violation:
                hard.append(rec)
            else:
                soft.append(rec)

        hard.sort(key=lambda x: x["rule_id"])
        soft.sort(key=lambda x: x["rule_id"])
        violated = sorted({r["rule_id"] for r in hard + soft if r["rule_id"] != "UNKNOWN"})
        decision = "REJECT" if hard else ("ESCALATE" if soft else "APPROVE")
        return {
            "po_id": _local(uri),
            "decision": decision,
            "violated_rules": violated,
            "hard_violations": hard,
            "soft_warnings": soft,
        }


def compute_kg_extraction_metrics(gold_ttl: Path, auto_ttl: Path) -> dict[str, Any]:
    """Compare materialized Gold KG vs Auto KG on critical enterprise facts."""
    g_gold = Graph().parse(str(gold_ttl), format="turtle")
    g_auto = Graph().parse(str(auto_ttl), format="turtle") if auto_ttl.exists() else Graph()

    # Check exact structural edges (normalized by ontology namespace local names)
    def edge_set(g: Graph, pred: URIRef) -> set[tuple[str, str]]:
        return {
            (_local(s).lower(), _local(o).lower())
            for s, _, o in g.triples((None, pred, None))
            if isinstance(s, URIRef)
        }

    def entity_set(g: Graph, cls: URIRef) -> set[str]:
        return {_local(s).lower() for s in g.subjects(RDF.type, cls) if isinstance(s, URIRef)}

    def prf1(pred_set: set[Any], gold_set: set[Any]) -> dict[str, Any]:
        tp = len(pred_set & gold_set)
        prec = tp / len(pred_set) if pred_set else 0.0
        rec = tp / len(gold_set) if gold_set else 1.0
        f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0
        return {
            "gold": len(gold_set),
            "extracted": len(pred_set),
            "tp": tp,
            "precision": round(prec, 4),
            "recall": round(rec, 4),
            "f1": round(f1, 4),
        }

    return {
        "auto_raw_triples": len(g_auto),
        "gold_raw_triples": len(g_gold),
        "organizations": prf1(entity_set(g_auto, ONT.Organization) | entity_set(g_auto, ONT.Vendor) | entity_set(g_auto, ONT.Customer), entity_set(g_gold, ONT.Vendor) | entity_set(g_gold, ONT.Customer)),
        "parent_hierarchy_edges": prf1(edge_set(g_auto, ONT.directParentOrg), edge_set(g_gold, ONT.directParentOrg)),
        "po_requests": prf1(entity_set(g_auto, ONT.PORequest), entity_set(g_gold, ONT.PORequest)),
        "certificates": prf1(entity_set(g_auto, ONT.Certificate), entity_set(g_gold, ONT.Certificate)),
    }

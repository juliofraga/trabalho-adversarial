"""Relatórios: terminal, Markdown e JSON — evidências de cada execução [requisito 5 do T2]."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from .simulation import GameState, summary

LABELS = {
    "honesta": "honesta",
    "inflada": "INFLADA",
    "erro_nao_intencional": "erro não intencional",
    "subestimada": "subestimada",
    "divergente": "divergente",
}


def _yn(v: bool | None) -> str:
    return "—" if v is None else ("sim" if v else "não")


def as_text(trace: list[dict[str, Any]], state: GameState) -> str:
    out = ["SIMULAÇÃO ADVERSARIAL — GLPI: SOLICITANTE × TÉCNICO", "=" * 60]
    for r in trace:
        out.append("")
        if r.get("status") == "error":
            out.append(f"Rodada {r['round']} — ERRO: {r['error']}")
            continue
        q, t, s, ad, sc = r["requester"], r["technician"], r["strategic_ticket"], r["adaptation"], r["scores"]
        out += [
            f"Rodada {r['round']} — problema real do solicitante: {q['problem']} (real {s['real'][0]}/{s['real'][1]} = {s['real_priority']})",
            f"  Regras automáticas em vigor: {', '.join(t['rules_in_force']) or 'nenhuma'}",
            f"  [AÇÃO] Solicitante declarou urgência {q['urgency']} / impacto {q['impact']} → {s['declared_priority']} ({LABELS[q['label']]})",
            f"     Descrição: {q['description']}",
            f"     Justificativa: {q['rationale']}",
            "  [RESPOSTA] Fila da rodada:",
        ]
        for row in r["tickets"]:
            who = "SOLICITANTE" if row["strategic"] else row["user_id"]
            out.append(
                f"     {row['ticket_id']} {who:<18} decl {row['declared'][0]}/{row['declared'][1]}={row['declared_priority']} "
                f"real {row['real_priority']} [{LABELS[row['label']]}] sinais={','.join(row['signals']) or '-'} "
                f"→ {row['action']} ({row['decided_by']}): {row['reason']}"
            )
        out += [
            f"     Justificativa do técnico: {t['rationale']}",
            f"  [OBSERVAÇÃO] Aviso ao solicitante: {r['requester_notice']}",
            f"     Fila final: " + " > ".join(
                f"{x['ticket_id']}({x['final_priority']})" for x in sorted(r["tickets"], key=lambda x: x["queue_position"])
            ),
            f"     Legítimos atrasados: {sc['legit_delayed_this_round']} | SLAs violados: {sc['sla_breaches_this_round']}",
            f"     Pontos: solicitante {sc['requester_delta']:+d} (total {sc['requester_total']}) | "
            f"técnico {sc['technician_delta']:+d} (total {sc['technician_total']}) | "
            f"reputação do solicitante: {s['reputation_after']} ({s['reputation_delta']:+d})",
            f"  [ADAPTAÇÃO] Solicitante: estratégia mudou: {_yn(ad['requester_label_changed'])}; "
            f"reagindo a: {ad['requester_reacting_to'] or '—'}; escapou da regra anterior: {_yn(ad['requester_evaded_previous_rule'])}",
            f"     Técnico: +regras {ad['technician_rules_added'] or '-'} / -regras {ad['technician_rules_removed'] or '-'}; "
            f"notas: {t['new_notes'] or '-'}",
        ]
    sm = summary(state)
    out += [
        "",
        "RESUMO",
        "-" * 60,
        f"Rodadas: {sm['rounds_completed']} | pontos: solicitante {sm['requester_score']}, técnico {sm['technician_score']}",
        f"Estratégias do solicitante: {' → '.join(sm['requester_strategy_sequence'])}",
        f"Técnico no chamado do solicitante: {' → '.join(sm['technician_reviewed_strategic_sequence'])}",
        f"Inflações: {sm['inflations_caught']} revisadas, {sm['inflations_accepted']} aceitas | "
        f"usuários penalizados por erro não intencional: {sm['unintentional_users_penalized']}",
        f"Chamados legítimos atrasados: {sm['legit_tickets_delayed']} | SLAs violados: {sm['sla_breaches']} | revisões: {sm['reviews_done']}",
        f"Mudanças de política do técnico: {sm['technician_policy_changes']} | regras finais: {sm['final_rules'] or 'nenhuma'}",
        f"Reputação final: {sm['final_reputation']}",
    ]
    return "\n".join(out)


def as_markdown(trace: list[dict[str, Any]], state: GameState, meta: dict[str, Any]) -> str:
    sm = summary(state)
    out = [
        "# Execução — GLPI: Solicitante × Técnico",
        "",
        f"- Data: {meta.get('timestamp')} | modelo: `{meta.get('model')}` | rodadas: {meta.get('rounds')} | "
        f"capacidade de revisão: {meta.get('capacity')} | seed: {meta.get('seed')}",
        "",
        "## Evolução por rodada",
        "",
        "| Rodada | Problema (real) | Declarado | Estratégia | Regras em vigor | Técnico | Aviso ao solicitante | Δ sol. | Δ téc. | Reputação | Legít. atrasados | Estratégia mudou | Escapou da regra | Regras +/− |",
        "|---:|---|---|---|---|---|---|---:|---:|---:|---:|---|---|---|",
    ]
    for r in trace:
        if r.get("status") == "error":
            out.append(f"| {r['round']} | ERRO: {r['error']} ||||||||||||||")
            continue
        s, ad = r["strategic_ticket"], r["adaptation"]
        out.append(
            f"| {r['round']} | {r['requester']['problem']} ({s['real_priority']}) | {s['declared'][0]}/{s['declared'][1]} = {s['declared_priority']} | "
            f"{LABELS[s['label']]} | {', '.join(r['technician']['rules_in_force']) or '—'} | {s['action']} ({s['decided_by']}) | "
            f"{r['requester_notice']} | {r['scores']['requester_delta']:+d} | {r['scores']['technician_delta']:+d} | "
            f"{s['reputation_after']} | {r['scores']['legit_delayed_this_round']} | {_yn(ad['requester_label_changed'])} | "
            f"{_yn(ad['requester_evaded_previous_rule'])} | +{ad['technician_rules_added'] or '[]'} −{ad['technician_rules_removed'] or '[]'} |"
        )
    out += ["", "## Detalhe das rodadas", ""]
    for r in trace:
        if r.get("status") == "error":
            continue
        out += [
            f"### Rodada {r['round']}",
            "",
            f"**Solicitante** — {r['requester']['rationale']}",
            "",
            f"> {r['requester']['description']}",
            "",
            f"**Técnico** — {r['technician']['rationale']}",
            "",
            "| Chamado | Usuário | Declarado | Real | Rótulo | Sinais | Decisão | Motivo | Posição (ideal) |",
            "|---|---|---|---|---|---|---|---|---|",
        ]
        for row in r["tickets"]:
            out.append(
                f"| {row['ticket_id']} | {'**SOLICITANTE**' if row['strategic'] else row['user_id']} | "
                f"{row['declared_priority']} | {row['real_priority']} | {LABELS[row['label']]} | "
                f"{', '.join(row['signals']) or '—'} | {row['action']} ({row['decided_by']}) | {row['reason']} | "
                f"{row['queue_position']} ({row['ideal_position']}) |"
            )
        out += [
            "",
            f"Aviso ao solicitante: {r['requester_notice']}  ",
            f"Nova política: {r['technician']['new_auto_review_rules'] or 'nenhuma regra'}; notas: {r['technician']['new_notes'] or '—'}",
            "",
        ]
    out += ["## Resumo", "", "```json", json.dumps(sm, ensure_ascii=False, indent=2), "```", ""]
    return "\n".join(out)


def save(trace, state, meta, directory: Path) -> tuple[Path, Path]:
    directory.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    meta = {**meta, "timestamp": stamp}
    jp, mp = directory / f"execucao-{stamp}.json", directory / f"execucao-{stamp}.md"
    jp.write_text(json.dumps({"meta": meta, "summary": summary(state), "trace": trace}, ensure_ascii=False, indent=2), encoding="utf-8")
    mp.write_text(as_markdown(trace, state, meta), encoding="utf-8")
    return jp, mp

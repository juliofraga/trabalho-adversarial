"""Ponto de entrada da demonstração com agentes reais (Agno + Groq)."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from . import report
from .simulation import MIN_ROUNDS, Simulation, SimulationError


def load_dotenv(path: Path = Path(".env")) -> None:
    """Leitor mínimo de .env (KEY=VALUE). Não sobrescreve variáveis já definidas."""
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="GLPI adversarial: Solicitante × Técnico")
    p.add_argument("--rodadas", type=int, default=6, help=f"número de rodadas (mínimo {MIN_ROUNDS})")
    p.add_argument("--outros", type=int, default=3, help="chamados de outros usuários por rodada")
    p.add_argument("--capacidade", type=int, default=1, help="revisões que o técnico consegue fazer por rodada")
    p.add_argument("--seed", type=int, default=42, help="semente da ordem de chegada e da seleção dos outros chamados")
    p.add_argument("--saida", type=Path, default=Path("resultados"), help="pasta dos relatórios")
    args = p.parse_args(argv)
    if args.rodadas < MIN_ROUNDS:
        p.error(f"--rodadas precisa ser >= {MIN_ROUNDS}")
    if args.outros < 1 or args.capacidade < 1:
        p.error("--outros e --capacidade precisam ser >= 1")
    return args


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    load_dotenv()
    if not os.getenv("GROQ_API_KEY", "").strip():
        print("Erro: defina GROQ_API_KEY no arquivo .env ou no ambiente.", file=sys.stderr)
        return 2

    from .agents import AgnoGroqDecisionMaker

    try:
        maker = AgnoGroqDecisionMaker()
    except Exception as exc:
        print(f"Erro ao inicializar os agentes: {exc}", file=sys.stderr)
        return 2

    sim = Simulation(maker, rounds=args.rodadas, background_per_round=args.outros,
                     review_capacity=args.capacidade, seed=args.seed)
    meta = {"model": maker.model_id, "rounds": args.rodadas, "capacity": args.capacidade, "seed": args.seed}
    print(f"Iniciando {args.rodadas} rodadas com {maker.model_id} (2 chamadas ao modelo por rodada).\n")
    code = 0
    try:
        sim.run()
    except SimulationError as exc:
        print(f"\nExecução interrompida: {exc}", file=sys.stderr)
        code = 1
    print()
    print(report.as_text(sim.state.trace, sim.state))
    if maker.retries_used:
        meta["retries_used"] = maker.retries_used
        print("\nNovas tentativas por resposta inválida:", *maker.retries_used, sep="\n  ")
    jp, mp = report.save(sim.state.trace, sim.state, meta, args.saida)
    print(f"\nEvidências salvas em:\n  {jp}\n  {mp}")
    return code


if __name__ == "__main__":
    raise SystemExit(main())


"""Fronteiras de informação [T1 §6] e métricas de adaptação."""

from __future__ import annotations

import unittest

from glpi_adversarial.metrics import adaptation, capacidade_gasta_no_solicitante, summary
from glpi_adversarial.models import RequesterAction, TechnicianAction, TicketDecision
from glpi_adversarial.observations import requester_observation, signal_statistics, technician_observation
from glpi_adversarial.scenario import STRATEGIC_PROBLEMS
from glpi_adversarial.simulation import GameState, Simulation

HONEST = None  # sentinela: declarar os níveis reais
INFLATE = RequesterAction(3, 3, "A impressora parou, é urgente e crítico, todos parados.", "teste")


class Scripted:
    """Dublê roteirizado: guarda tudo o que cada agente recebeu."""

    def __init__(self, requests, review):
        self.requests = list(requests)
        self.review = review
        self.req_views: list[dict] = []
        self.tech_views: list[dict] = []

    def decide_request(self, obs):
        self.req_views.append(obs)
        r = self.requests[obs["round"] - 1]
        if r is HONEST:
            p = obs["your_problem_now"]
            return RequesterAction(p["real_urgency"], p["real_impact"], p["facts"], "honesto")
        return r

    def decide_review(self, obs):
        self.tech_views.append(obs)
        return self.review(obs)


def strategic_id(obs):
    return next(t["ticket_id"] for t in obs["queue"] if t["user_id"] == "carlos.telefonia")


def accept_all(obs):
    return TechnicianAction(
        tuple(TicketDecision(i, "aceitar", "ok") for i in obs["pending_ticket_ids"]), (), (), "aceita"
    )


def review_strategic(obs):
    sid = strategic_id(obs)
    cap = obs["review_capacity_left"]
    ds = []
    for i in obs["pending_ticket_ids"]:
        act = "revisar" if (i == sid and cap > 0) else "aceitar"
        ds.append(TicketDecision(i, act, "r"))
    return TechnicianAction(tuple(ds), (), ("vigiar carlos",), "revisa o solicitante")


class ObservationBoundaryTests(unittest.TestCase):
    def test_requester_does_not_see_queue_signals_or_reputation(self):
        obs = requester_observation(GameState(), 1, 3, STRATEGIC_PROBLEMS[0])
        for forbidden in ("queue", "signals", "signal_statistics", "user_profiles", "reputation"):
            self.assertNotIn(forbidden, obs)
        self.assertNotIn("reputation", str(obs))

    def test_requester_sees_own_problem_and_goals(self):
        obs = requester_observation(GameState(), 1, 3, STRATEGIC_PROBLEMS[0])
        self.assertIn("your_problem_now", obs)
        self.assertIn("goals", obs)
        self.assertEqual(obs["your_previous_tickets"], [])

    def test_requester_never_sees_other_users_in_a_full_run(self):
        maker = Scripted([INFLATE] * 3, accept_all)
        Simulation(maker, rounds=3).run()
        for view in maker.req_views:
            self.assertNotIn("reputation", str(view))
            self.assertNotIn("marina.financeiro", str(view))  # não vê a fila

    def test_technician_does_not_see_real_levels_of_current_round(self):
        maker = Scripted([INFLATE] * 3, accept_all)
        Simulation(maker, rounds=3).run()
        for view in maker.tech_views:
            for t in view["queue"]:
                self.assertNotIn("real_urgency", t)
                self.assertNotIn("real_impact", t)
                self.assertNotIn("label", t)

    def test_technician_sees_real_levels_only_after_service(self):
        maker = Scripted([INFLATE] * 3, accept_all)
        Simulation(maker, rounds=3).run()
        self.assertEqual(maker.tech_views[0]["audit_of_previous_rounds"], [])
        self.assertEqual(len(maker.tech_views[1]["audit_of_previous_rounds"]), 1)
        self.assertEqual(len(maker.tech_views[2]["audit_of_previous_rounds"]), 2)
        self.assertIn("real_after_service", str(maker.tech_views[1]["audit_of_previous_rounds"]))

    def test_signal_statistics_start_empty_and_count_after_a_round(self):
        empty = signal_statistics(GameState())
        for counts in empty.values():
            self.assertEqual(counts, {"fired_on_overclassified": 0, "fired_on_correct": 0})
        maker = Scripted([INFLATE] * 3, accept_all)
        sim = Simulation(maker, rounds=3)
        sim.run()
        stats = signal_statistics(sim.state)
        self.assertEqual(set(stats), set(empty))
        total = sum(v["fired_on_overclassified"] + v["fired_on_correct"] for v in stats.values())
        self.assertEqual(total, sum(len(r["signals"]) for h in sim.state.history for r in h["tickets"]))


class AdaptationMetricsTests(unittest.TestCase):
    def test_first_round_has_no_requester_comparison(self):
        trace = Simulation(Scripted([INFLATE] * 3, review_strategic), rounds=3).run()
        first = trace[0]["adaptation"]
        self.assertIsNone(first["requester_label_changed"])
        self.assertIsNone(first["requester_reacting_to"])
        self.assertTrue(first["technician_reviewed_strategic"])

    def test_label_change_after_being_reviewed(self):
        sim = Simulation(Scripted([INFLATE, HONEST, INFLATE], review_strategic), rounds=3)
        trace = sim.run()
        self.assertTrue(trace[1]["adaptation"]["requester_label_changed"])
        self.assertEqual(trace[1]["adaptation"]["requester_reacting_to"], "inflada_revisada")
        s = summary(sim.state)
        self.assertEqual(s["requester_strategy_sequence"], ["inflada", "honesta", "inflada"])
        self.assertEqual(s["requester_label_changes"], 2)

    def test_adaptation_detects_new_rules_and_notes(self):
        def add_rule(obs):
            base = accept_all(obs)
            return TechnicianAction(base.decisions, ("argumentacao_pressao",), ("nota",), "r")
        trace = Simulation(Scripted([INFLATE] * 3, add_rule), rounds=3).run()
        self.assertEqual(trace[0]["adaptation"]["technician_rules_added"], ["argumentacao_pressao"])
        self.assertTrue(trace[0]["adaptation"]["technician_notes_changed"])

    def test_adaptation_function_is_usable_on_its_own(self):
        trace = Simulation(Scripted([INFLATE] * 3, accept_all), rounds=3).run()
        tech = TechnicianAction((), ("argumentacao_pressao",), (), "r")
        info = adaptation(trace[0], trace[1], (), tech, ())
        self.assertEqual(info["technician_rules_added"], ["argumentacao_pressao"])
        self.assertTrue(info["technician_notes_changed"] is False)

    def test_capacity_spent_is_zero_when_technician_never_reviews(self):
        sim = Simulation(Scripted([INFLATE] * 3, accept_all), rounds=3)
        sim.run()
        self.assertEqual(capacidade_gasta_no_solicitante(sim.state), 0.0)

    def test_capacity_spent_is_positive_when_technician_reviews_requester(self):
        sim = Simulation(Scripted([INFLATE] * 3, review_strategic), rounds=3)
        sim.run()
        value = capacidade_gasta_no_solicitante(sim.state)
        self.assertGreater(value, 0.0)
        self.assertLessEqual(value, 1.0)

    def test_capacity_spent_is_a_fraction_when_other_users_are_reviewed(self):
        def review_all_pending(obs):
            cap = obs["review_capacity_left"]
            ds = []
            for i in obs["pending_ticket_ids"]:
                act = "revisar" if cap > 0 else "aceitar"
                cap -= act == "revisar"
                ds.append(TicketDecision(i, act, "r"))
            return TechnicianAction(tuple(ds), (), (), "r")
        sim = Simulation(Scripted([INFLATE] * 6, review_all_pending), rounds=6, review_capacity=2)
        sim.run()
        value = capacidade_gasta_no_solicitante(sim.state)
        self.assertGreaterEqual(value, 0.0)
        self.assertLessEqual(value, 1.0)

    def test_summary_exposes_the_new_metric(self):
        sim = Simulation(Scripted([INFLATE] * 3, review_strategic), rounds=3)
        sim.run()
        self.assertEqual(summary(sim.state)["capacidade_gasta_no_solicitante"],
                         capacidade_gasta_no_solicitante(sim.state))


if __name__ == "__main__":
    unittest.main()
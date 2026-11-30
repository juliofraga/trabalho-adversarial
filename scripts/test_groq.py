from glpi_adversarial.agents import AgnoGroqDecisionMaker, RequesterOutput
from dotenv import load_dotenv

load_dotenv()

def main():
    decision_maker = AgnoGroqDecisionMaker()

    result = decision_maker._call(
        agent=decision_maker._requester,
        role="solicitante",
        prompt=(
            "Um usuário está sem acesso ao sistema de gestão de pessoas. "
            "O problema afeta apenas ele e não impede outras atividades. "
            "Gere a classificação e a descrição do chamado."
        ),
        schema=RequesterOutput,
    )

    print("\nResposta recebida:")
    print(result.model_dump_json(indent=2))


if __name__ == "__main__":
    main()
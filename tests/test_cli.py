"""Testes de validação dos argumentos da linha de comando (sem chamadas à API)."""

from __future__ import annotations

from pathlib import Path

import pytest

from glpi_adversarial.cli import load_dotenv, parse_args


# ---------------------------------------------------------------------------
# parse_args — valores padrão
# ---------------------------------------------------------------------------


def test_parse_args_valores_padrao():
    args = parse_args([])
    assert args.rodadas == 6
    assert args.outros == 3
    assert args.capacidade == 1
    assert args.seed == 42
    assert args.saida == Path("resultados")


# ---------------------------------------------------------------------------
# parse_args — argumentos explícitos
# ---------------------------------------------------------------------------


def test_parse_args_aceita_argumentos_validos():
    args = parse_args(["--rodadas", "10", "--outros", "5", "--capacidade", "2",
                       "--seed", "7", "--saida", "saida_teste"])
    assert args.rodadas == 10
    assert args.outros == 5
    assert args.capacidade == 2
    assert args.seed == 7
    assert args.saida == Path("saida_teste")


# ---------------------------------------------------------------------------
# parse_args — validações de erro
# ---------------------------------------------------------------------------


def test_parse_args_rejeita_rodadas_abaixo_do_minimo():
    with pytest.raises(SystemExit) as exc_info:
        parse_args(["--rodadas", "2"])
    assert exc_info.value.code != 0


def test_parse_args_rejeita_outros_zero():
    with pytest.raises(SystemExit) as exc_info:
        parse_args(["--outros", "0"])
    assert exc_info.value.code != 0


def test_parse_args_rejeita_capacidade_zero():
    with pytest.raises(SystemExit) as exc_info:
        parse_args(["--capacidade", "0"])
    assert exc_info.value.code != 0


def test_parse_args_rejeita_argumento_nao_numerico():
    with pytest.raises(SystemExit) as exc_info:
        parse_args(["--rodadas", "abc"])
    assert exc_info.value.code != 0


# ---------------------------------------------------------------------------
# load_dotenv
# ---------------------------------------------------------------------------


def test_load_dotenv_ignora_arquivo_inexistente(tmp_path):
    # Não deve lançar exceção quando o arquivo não existe.
    load_dotenv(tmp_path / "nao_existe.env")


def test_load_dotenv_carrega_chave_valor(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text('GROQ_API_KEY="chave-de-teste"\n', encoding="utf-8")
    monkeypatch.delenv("GROQ_API_KEY", raising=False)

    load_dotenv(env_file)

    import os
    assert os.environ.get("GROQ_API_KEY") == "chave-de-teste"


def test_load_dotenv_nao_sobrescreve_variavel_existente(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text("GROQ_API_KEY=nova-chave\n", encoding="utf-8")
    monkeypatch.setenv("GROQ_API_KEY", "chave-original")

    load_dotenv(env_file)

    import os
    assert os.environ.get("GROQ_API_KEY") == "chave-original"


def test_load_dotenv_ignora_comentarios_e_linhas_vazias(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "# comentário\n\nCHAVE_TESTE=valor\n",
        encoding="utf-8",
    )
    monkeypatch.delenv("CHAVE_TESTE", raising=False)

    load_dotenv(env_file)

    import os
    assert os.environ.get("CHAVE_TESTE") == "valor"

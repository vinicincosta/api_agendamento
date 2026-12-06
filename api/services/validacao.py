from datetime import datetime

from flask import request


class ErroApi(Exception):
    def __init__(self, mensagem, status=400):
        super().__init__(mensagem)
        self.mensagem = mensagem
        self.status = status


def corpo_json():
    dados = request.get_json(silent=True)
    if not isinstance(dados, dict):
        raise ErroApi("Envie um JSON válido")
    return dados


def texto(dados, campo, maximo, obrigatorio=True):
    valor = dados.get(campo)
    if valor is None or valor == "":
        if obrigatorio:
            raise ErroApi(f'O campo "{campo}" é obrigatório')
        return None
    if not isinstance(valor, str):
        raise ErroApi(f'O campo "{campo}" deve ser texto')
    valor = valor.strip()
    if obrigatorio and not valor:
        raise ErroApi(f'O campo "{campo}" é obrigatório')
    if len(valor) > maximo:
        raise ErroApi(f'O campo "{campo}" aceita no máximo {maximo} caracteres')
    return valor or None


def inteiro(valor, campo):
    if isinstance(valor, bool) or not str(valor).isdecimal():
        raise ErroApi(f'O campo "{campo}" deve ser um número inteiro')
    return int(valor)


def booleano(valor, campo):
    if not isinstance(valor, bool):
        raise ErroApi(f'O campo "{campo}" deve ser true ou false')
    return valor


def data_hora(valor, campo):
    """Aceita 2026-12-07T09:00, sempre no horário local da clínica."""
    try:
        return datetime.strptime(valor, "%Y-%m-%dT%H:%M")
    except (TypeError, ValueError):
        raise ErroApi(f'O campo "{campo}" deve estar no formato AAAA-MM-DDTHH:MM')

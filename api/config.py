import os
from datetime import time, timedelta

from dotenv import load_dotenv

load_dotenv()


def _obrigatoria(nome):
    valor = os.environ.get(nome)
    if not valor:
        raise RuntimeError(f"Defina a variável de ambiente {nome} (veja .env.example)")
    return valor


def _hora(nome, padrao):
    valor = os.environ.get(nome, padrao)
    return time.fromisoformat(valor) if valor else None


DATABASE_URL = _obrigatoria("DATABASE_URL")
JWT_SECRET_KEY = _obrigatoria("JWT_SECRET_KEY")
if len(JWT_SECRET_KEY) < 32:
    raise RuntimeError("JWT_SECRET_KEY precisa ter pelo menos 32 caracteres")

JWT_EXPIRACAO = timedelta(hours=8)
CORS_ORIGINS = [o.strip() for o in os.environ.get("CORS_ORIGINS", "").split(",") if o.strip()]

FUSO = "America/Sao_Paulo"
DURACAO_PADRAO_MIN = 30
HORA_ABERTURA = time(7, 0)
HORA_FECHAMENTO = time(18, 0)

# Almoço vale para todos os médicos. Deixe as duas variáveis vazias para desativar.
ALMOCO_INICIO = _hora("ALMOCO_INICIO", "12:00")
ALMOCO_FIM = _hora("ALMOCO_FIM", "13:00")

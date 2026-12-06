"""Regras da agenda. POST e PUT usam as mesmas funções."""
from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy import or_, select

import config
from models import Bloqueio, Consulta, Medico
from services.validacao import ErroApi

# Status que ocupam o horário. "cancelada" libera a vaga.
STATUS_OCUPAM = ("agendada", "realizada", "faltou")
STATUS_VALIDOS = STATUS_OCUPAM + ("cancelada",)


def agora():
    # O servidor (Render, Vercel, Docker) costuma estar em UTC
    return datetime.now(ZoneInfo(config.FUSO)).replace(tzinfo=None)


def travar_medico(db_session, medico_id):
    """
    Bloqueia a linha do médico até o commit/rollback.
    Duas marcações simultâneas para o mesmo médico entram em fila.
    """
    medico = db_session.execute(
        select(Medico).where(Medico.id_medico == medico_id).with_for_update()
    ).scalar()
    if not medico:
        raise ErroApi("Médico não encontrado", 404)
    if not medico.ativo:
        raise ErroApi("Médico inativo")
    return medico


def validar_horario(db_session, medico_id, inicio, fim, ignorar_id=None):
    if fim <= inicio:
        raise ErroApi("O fim deve ser depois do início")
    if inicio < agora():
        raise ErroApi("Não é possível marcar no passado")
    if inicio.date() != fim.date():
        raise ErroApi("A consulta deve começar e terminar no mesmo dia")
    if inicio.weekday() > 4:
        raise ErroApi("A clínica atende apenas de segunda a sexta")
    if inicio.time() < config.HORA_ABERTURA or fim.time() > config.HORA_FECHAMENTO:
        raise ErroApi("Horário fora do expediente (07:00 às 18:00)")
    if config.ALMOCO_INICIO and config.ALMOCO_FIM:
        if inicio.time() < config.ALMOCO_FIM and fim.time() > config.ALMOCO_INICIO:
            raise ErroApi("Horário dentro do intervalo de almoço")

    bloqueio = db_session.execute(
        select(Bloqueio)
        .where(or_(Bloqueio.medico_id.is_(None), Bloqueio.medico_id == medico_id))
        .where(Bloqueio.inicio < fim, Bloqueio.fim > inicio)
        .limit(1)
    ).scalar()
    if bloqueio:
        raise ErroApi(f"Agenda bloqueada: {bloqueio.motivo}", 409)

    sql = (
        select(Consulta.id_consulta)
        .where(Consulta.medico_id == medico_id)
        .where(Consulta.status.in_(STATUS_OCUPAM))
        .where(Consulta.inicio < fim, Consulta.fim > inicio)
        .limit(1)
    )
    if ignorar_id:
        sql = sql.where(Consulta.id_consulta != ignorar_id)
    if db_session.execute(sql).scalar():
        raise ErroApi("O médico já tem consulta nesse horário", 409)

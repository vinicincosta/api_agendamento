from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Index, Integer, String, create_engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import declarative_base, relationship, sessionmaker
from werkzeug.security import check_password_hash, generate_password_hash

import config

opcoes = {"pool_pre_ping": True}
if config.DATABASE_URL.startswith("mysql"):
    # Sem isso o MySQL (REPEATABLE READ) pode checar conflito olhando dados antigos
    opcoes["isolation_level"] = "READ COMMITTED"
    opcoes["pool_recycle"] = 280

engine = create_engine(config.DATABASE_URL, **opcoes)
session_local = sessionmaker(bind=engine)
Base = declarative_base()


def formatar(data):
    return data.strftime("%Y-%m-%dT%H:%M") if data else None


class Salvar:
    def save(self, db_session):
        try:
            db_session.add(self)
            db_session.commit()
        except SQLAlchemyError:
            db_session.rollback()
            raise


class Medico(Salvar, Base):
    __tablename__ = "medicos"
    id_medico = Column(Integer, primary_key=True)
    nome = Column(String(120), nullable=False)
    crm = Column(String(30), nullable=True)  # registro no conselho (CRM, CRN, CREFITO...)
    especialidade = Column(String(80), nullable=False)
    ativo = Column(Boolean, nullable=False, default=True)

    def serialize_medico(self):
        return {
            "id_medico": self.id_medico,
            "nome": self.nome,
            "crm": self.crm,
            "especialidade": self.especialidade,
            "ativo": self.ativo,
        }


class Usuario(Salvar, Base):
    __tablename__ = "usuarios"
    id_usuario = Column(Integer, primary_key=True)
    nome = Column(String(120), nullable=False)
    email = Column(String(160), nullable=False, unique=True)
    senha_hash = Column(String(255), nullable=False)
    papel = Column(String(20), nullable=False)  # admin | secretaria | medico
    medico_id = Column(Integer, ForeignKey("medicos.id_medico"), nullable=True, unique=True)
    ativo = Column(Boolean, nullable=False, default=True)

    def set_senha_hash(self, senha):
        self.senha_hash = generate_password_hash(senha)

    def check_password_hash(self, senha):
        return check_password_hash(self.senha_hash, senha)

    def serialize_usuario(self):
        # senha_hash nunca sai da API
        return {
            "id_usuario": self.id_usuario,
            "nome": self.nome,
            "email": self.email,
            "papel": self.papel,
            "medico_id": self.medico_id,
            "ativo": self.ativo,
        }


class Cliente(Salvar, Base):
    __tablename__ = "clientes"
    id_cliente = Column(Integer, primary_key=True)
    nome = Column(String(120), nullable=False, index=True)
    telefone = Column(String(20), nullable=False)
    cpf = Column(String(11), nullable=True, unique=True)

    def serialize_cliente(self):
        return {
            "id_cliente": self.id_cliente,
            "nome": self.nome,
            "telefone": self.telefone,
            "cpf": self.cpf,
        }


class Consulta(Salvar, Base):
    __tablename__ = "consultas"
    id_consulta = Column(Integer, primary_key=True)
    medico_id = Column(Integer, ForeignKey("medicos.id_medico"), nullable=False)
    cliente_id = Column(Integer, ForeignKey("clientes.id_cliente"), nullable=False)
    inicio = Column(DateTime, nullable=False)
    fim = Column(DateTime, nullable=False)
    status = Column(String(20), nullable=False, default="agendada")
    observacao = Column(String(500), nullable=True)

    medico = relationship(Medico)
    cliente = relationship(Cliente)

    __table_args__ = (Index("ix_consulta_medico_inicio", "medico_id", "inicio"),)

    def serialize_consulta(self):
        return {
            "id_consulta": self.id_consulta,
            "medico_id": self.medico_id,
            "medico_nome": self.medico.nome,
            "cliente_id": self.cliente_id,
            "cliente_nome": self.cliente.nome,
            "cliente_telefone": self.cliente.telefone,
            "inicio": formatar(self.inicio),
            "fim": formatar(self.fim),
            "status": self.status,
            "observacao": self.observacao,
        }


class Bloqueio(Salvar, Base):
    """Feriado ou recesso (medico_id vazio = clínica toda), férias ou folga de um médico."""
    __tablename__ = "bloqueios"
    id_bloqueio = Column(Integer, primary_key=True)
    medico_id = Column(Integer, ForeignKey("medicos.id_medico"), nullable=True)
    inicio = Column(DateTime, nullable=False)
    fim = Column(DateTime, nullable=False)
    motivo = Column(String(160), nullable=False)

    def serialize_bloqueio(self):
        return {
            "id_bloqueio": self.id_bloqueio,
            "medico_id": self.medico_id,
            "inicio": formatar(self.inicio),
            "fim": formatar(self.fim),
            "motivo": self.motivo,
        }


def init_db():
    Base.metadata.create_all(bind=engine)


if __name__ == "__main__":
    init_db()
    print("Tabelas criadas.")

"""Cria o primeiro administrador. Rode uma vez: python criar_admin.py"""
from getpass import getpass

from models import Usuario, init_db, session_local

init_db()
nome = input("Nome: ").strip()
email = input("E-mail: ").strip().lower()
senha = getpass("Senha (mín. 8): ")
if not nome or not email or len(senha) < 8:
    raise SystemExit("Preencha nome, e-mail e uma senha com 8+ caracteres.")

db_session = session_local()
try:
    admin = Usuario(nome=nome, email=email, papel="admin", ativo=True)
    admin.set_senha_hash(senha)
    admin.save(db_session)
    print("Administrador criado.")
finally:
    db_session.close()

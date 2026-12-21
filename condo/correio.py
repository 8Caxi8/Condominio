import os
import smtplib
from email.message import EmailMessage
from .errors import ManagerError


def enviar(para: str, assunto: str, corpo: str) -> None:
    msg = EmailMessage()
    remetente = os.environ.get("CONDO_EMAIL_REMETENTE", None)
    if remetente is None:
        raise ManagerError("CONDO_EMAIL_REMETENTE não está definido "
                           "(ver .env.exemplo)")
    msg["From"] = remetente
    msg["To"] = para
    msg["Subject"] = assunto
    msg.set_content(corpo)

    if os.environ.get("CONDO_EMAIL", "terminal") == "terminal":
        print("--- email (modo terminal, não enviado) ---")
        print(f"De: {msg['From']}\n"
              f"Para: {msg['To']}\n"
              f"Assunto: {msg['Subject']}\n")
        print(msg.get_content())
        print("---")
        return

    email_pass = os.environ.get("CONDO_SMTP_PASSWORD", None)
    if not email_pass:
        raise ManagerError("CONDO_SMTP_PASSWORD não está definido "
                           "(ver .env.exemplo)")

    try:
        with smtplib.SMTP("smtp.gmail.com", 587, timeout=10) as s:
            s.starttls()
            s.login(remetente, email_pass)
            s.send_message(msg)

    except (smtplib.SMTPException, OSError) as e:
        raise ManagerError(f"não foi possível enviar o email: {e}") from e


def texto_convite(nome: str, link: str, dias: int) -> tuple[str, str]:
    assunto = "Convite para o site do Condomínio N.º 16"
    corpo = (f"Olá {nome},\n\n"
             "Foi criado um convite para acederes ao site do "
             "Condomínio N.º 16, onde podes ver as contas da "
             "tua fração.\n\n"
             f"Para criares a tua conta, abre este link:\n{link}\n\n"
             f"O link é pessoal e válido durante {dias} dias.\n\n"
             "Condomínio N.º 16 – Rua Bairro de Nova Brasília")

    return assunto, corpo

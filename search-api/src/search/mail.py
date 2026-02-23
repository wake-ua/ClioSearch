# Envio correo
import os
import smtplib
from email.message import EmailMessage
from pydantic import BaseModel, HttpUrl, Field

class DSRegistration(BaseModel):
    url: HttpUrl
    name: str
    category: str = Field(default="Other")
    description: str = Field(default=None, max_length=800)
    contactEmail: str = Field(default=None)
    sponsor: str = Field(default=None)
    technicalComponents: str = Field(default=None)


class EmailSender:
    def __init__(self):
        self.smtp_server = os.getenv("SMTP_HOST")
        self.smtp_port = int(os.getenv("SMTP_PORT", "587"))
        self.smtp_user = os.getenv("SMTP_USER")
        self.smtp_password = os.getenv("SMTP_PASS")
        self.smtp_from = os.getenv("SMTP_FROM")
        self.admin_to = os.getenv("ADMIN_TO")

    def generate_body(self, data: DSRegistration) -> EmailMessage:
        msg = EmailMessage()
        msg["Subject"] = f"New request: {data.name}"
        msg["From"] = self.smtp_from
        msg["To"] = self.admin_to

        msg.set_content(
            f"""Hello,

                A new request has been received to register a new data space in the CLIO catalog. Details:

                - Site name: {data.name}
                - URL: {data.url}
                - Category: {data.category}
                - Description: {data.description}
                - Technology used: {data.technicalComponents}
                - Data space authority: {data.sponsor}
                - Contact email: {data.contactEmail}

                Best regards
                """)
        return msg

    def send_email(self, msg: EmailMessage) -> None:
        if not self.smtp_server or not self.smtp_from or not self.admin_to:
            raise RuntimeError("Missing environment variables SMTP_HOST/SMTP_FROM/ADMIN_TO")

        # SMTP (587) with STARTTLS usually
        with smtplib.SMTP(self.smtp_server, self.smtp_port) as server:
            server.ehlo()
            if self.smtp_user:
                server.login(self.smtp_user, self.smtp_password)
            server.send_message(msg)

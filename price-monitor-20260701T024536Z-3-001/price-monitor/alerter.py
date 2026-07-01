"""
alerter.py - Sistema de alertas e notificações
Responsável por verificar preços e enviar alertas.
"""

import logging
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from typing import Optional

from database import PriceDatabase
from config import ALERT_CONFIG, EMAIL_CONFIG

logger = logging.getLogger(__name__)


class PriceAlerter:
    """Sistema de alertas de preço."""

    def __init__(self, db: PriceDatabase):
        self.db = db

    def check_and_alert(self, product_id: int, product_name: str, current_price: float, target_price: float) -> bool:
        """
        Verifica se o preço atingiu o alvo e envia alerta se necessário.
        
        Returns:
            True se alerta foi enviado, False caso contrário
        """
        if not ALERT_CONFIG["enabled"]:
            return False

        # Verifica se já enviou alerta recentemente (evita spam)
        if self.db.was_alert_sent_recently(product_id, hours=24):
            logger.debug(f"Alerta já enviado recentemente para '{product_name}'")
            return False

        should_alert = False

        # Condição 1: Preço abaixo do alvo
        if current_price <= target_price:
            should_alert = True
            logger.info(f"Preço de '{product_name}' abaixo do alvo!")

        # Condição 2: Queda significativa em relação ao último preço
        last_price = self.db.get_last_price(product_id)
        if last_price and last_price > 0:
            drop_percent = ((last_price - current_price) / last_price) * 100
            threshold = ALERT_CONFIG["price_drop_threshold_percent"]
            if drop_percent >= threshold:
                should_alert = True
                logger.info(f"Queda de {drop_percent:.1f}% detectada em '{product_name}'")

        if should_alert:
            self._send_console_alert(product_name, current_price, target_price, last_price)
            self.db.save_alert(product_id, current_price, target_price)

            if ALERT_CONFIG["email_alerts"]:
                self._send_email_alert(product_name, current_price, target_price)

            return True

        return False

    def _send_console_alert(self, name: str, price: float, target: float, last_price: Optional[float]) -> None:
        """Exibe alerta no console."""
        print("\n" + "=" * 60)
        print("🔔 ALERTA DE PREÇO!")
        print("=" * 60)
        print(f"📦 Produto: {name}")
        print(f"💰 Preço atual: R$ {price:,.2f}")
        print(f"🎯 Preço alvo:  R$ {target:,.2f}")

        if last_price:
            diff = last_price - price
            diff_pct = (diff / last_price) * 100
            arrow = "↓" if diff > 0 else "↑"
            print(f"📊 Variação:   {arrow} R$ {abs(diff):,.2f} ({abs(diff_pct):.1f}%)")

        print("=" * 60 + "\n")

    def _send_email_alert(self, name: str, price: float, target: float) -> None:
        """Envia alerta por email (se configurado)."""
        if not EMAIL_CONFIG["sender_email"] or not EMAIL_CONFIG["recipient_email"]:
            logger.warning("Email não configurado. Pulando envio de alerta por email.")
            return

        try:
            msg = MIMEMultipart()
            msg["From"] = EMAIL_CONFIG["sender_email"]
            msg["To"] = EMAIL_CONFIG["recipient_email"]
            msg["Subject"] = f"🔔 Alerta de Preço: {name}"

            body = f"""
            <h2>🔔 Alerta de Preço!</h2>
            <p><strong>Produto:</strong> {name}</p>
            <p><strong>Preço atual:</strong> R$ {price:,.2f}</p>
            <p><strong>Preço alvo:</strong> R$ {target:,.2f}</p>
            <p><em>Verificação automática — Price Monitor</em></p>
            """
            msg.attach(MIMEText(body, "html"))

            with smtplib.SMTP(EMAIL_CONFIG["smtp_server"], EMAIL_CONFIG["smtp_port"]) as server:
                server.starttls()
                server.login(EMAIL_CONFIG["sender_email"], EMAIL_CONFIG["sender_password"])
                server.send_message(msg)

            logger.info(f"Email de alerta enviado para {EMAIL_CONFIG['recipient_email']}")
        except Exception as e:
            logger.error(f"Erro ao enviar email: {e}")

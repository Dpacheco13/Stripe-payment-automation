"""
Enhanced Slack Handler
Sends detailed payment completion notifications to Slack
"""

import os
import logging
from typing import Optional, Dict, Any
from datetime import datetime

import aiohttp

logger = logging.getLogger(__name__)


class SlackHandler:
    """Enhanced Slack handler with formatted notifications"""
    
    def __init__(self):
        """Initialize Slack handler"""
        self.webhook_url = os.getenv("SLACK_WEBHOOK_URL")
        self.channel = os.getenv("SLACK_CHANNEL", "#payments")
        
        if not self.webhook_url:
            logger.warning("SLACK_WEBHOOK_URL not set - Slack notifications disabled")
        else:
            logger.info(f"Slack handler initialized for channel: {self.channel}")
    
    async def send_notification(self, message: str) -> bool:
        """
        Send a plain text message to Slack
        
        Args:
            message: Message text to send
        
        Returns:
            True if successful, False otherwise
        """
        
        if not self.webhook_url:
            logger.warning("Slack webhook URL not configured")
            return False
        
        try:
            payload = {
                "text": message,
                "mrkdwn": True,
                "channel": self.channel
            }
            
            async with aiohttp.ClientSession() as session:
                async with session.post(self.webhook_url, json=payload, timeout=aiohttp.ClientTimeout(total=10)) as response:
                    if response.status == 200:
                        logger.info("Slack notification sent successfully")
                        return True
                    else:
                        error_text = await response.text()
                        logger.error(f"Slack API error: {response.status} - {error_text}")
                        return False
        
        except asyncio.TimeoutError:
            logger.error("Slack notification request timed out")
            return False
        except Exception as e:
            logger.error(f"Error sending Slack notification: {e}", exc_info=True)
            return False
    
    async def send_payment_complete_alert(
        self,
        customer_name: str,
        total_paid: float,
        total_amount: float,
        charge_id: str = ""
    ) -> bool:
        """
        Send a formatted payment completion alert to Slack
        
        Args:
            customer_name: Name of the customer
            total_paid: Total amount paid
            total_amount: Total contract amount
            charge_id: Stripe charge ID
        
        Returns:
            True if successful, False otherwise
        """
        
        timestamp = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC")
        
        message = (
            f"✅ *Payment Complete*\n"
            f"*Customer:* {customer_name}\n"
            f"*Amount Paid:* ${total_paid:,.2f}\n"
            f"*Total Amount:* ${total_amount:,.2f}\n"
            f"*Status:* Ready to pause subscription in Stripe\n"
            f"*Timestamp:* {timestamp}"
        )
        
        if charge_id:
            message += f"\n*Charge ID:* `{charge_id}`"
        
        return await self.send_notification(message)
    
    async def send_payment_received_alert(
        self,
        customer_name: str,
        payment_amount: float,
        total_paid: float,
        total_amount: float,
        remaining: float,
        charge_id: str = ""
    ) -> bool:
        """
        Send a payment received alert (for split payments)
        
        Args:
            customer_name: Name of the customer
            payment_amount: Amount of this payment
            total_paid: Total paid so far
            total_amount: Total contract amount
            remaining: Remaining balance
            charge_id: Stripe charge ID
        
        Returns:
            True if successful, False otherwise
        """
        
        timestamp = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC")
        percentage = (total_paid / total_amount * 100) if total_amount > 0 else 0
        
        message = (
            f"💰 *Payment Received*\n"
            f"*Customer:* {customer_name}\n"
            f"*Payment Amount:* ${payment_amount:,.2f}\n"
            f"*Total Paid:* ${total_paid:,.2f}\n"
            f"*Total Amount:* ${total_amount:,.2f}\n"
            f"*Remaining:* ${remaining:,.2f}\n"
            f"*Progress:* {percentage:.1f}%\n"
            f"*Timestamp:* {timestamp}"
        )
        
        if charge_id:
            message += f"\n*Charge ID:* `{charge_id}`"
        
        return await self.send_notification(message)
    
    async def send_error_alert(
        self,
        error_message: str,
        customer_name: str = "",
        charge_id: str = ""
    ) -> bool:
        """
        Send an error alert to Slack
        
        Args:
            error_message: Description of the error
            customer_name: Customer name if available
            charge_id: Stripe charge ID if available
        
        Returns:
            True if successful, False otherwise
        """
        
        timestamp = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC")
        
        message = (
            f"⚠️ *Payment Processing Error*\n"
            f"*Error:* {error_message}\n"
            f"*Timestamp:* {timestamp}"
        )
        
        if customer_name:
            message = f"*Customer:* {customer_name}\n" + message
        
        if charge_id:
            message += f"\n*Charge ID:* `{charge_id}`"
        
        return await self.send_notification(message)
    
    async def send_webhook_status(
        self,
        status: str,
        event_type: str,
        event_id: str,
        details: Dict[str, Any] = None
    ) -> bool:
        """
        Send webhook processing status to Slack
        
        Args:
            status: Status (success, error, warning)
            event_type: Type of webhook event
            event_id: Stripe event ID
            details: Additional details dictionary
        
        Returns:
            True if successful, False otherwise
        """
        
        status_emoji = {
            "success": "✅",
            "error": "❌",
            "warning": "⚠️"
        }.get(status, "ℹ️")
        
        timestamp = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC")
        
        message = (
            f"{status_emoji} *Webhook Event*\n"
            f"*Status:* {status.upper()}\n"
            f"*Event Type:* {event_type}\n"
            f"*Event ID:* `{event_id}`\n"
            f"*Timestamp:* {timestamp}"
        )
        
        if details:
            for key, value in details.items():
                message += f"\n*{key}:* {value}"
        
        return await self.send_notification(message)


# Import asyncio for timeout handling
import asyncio

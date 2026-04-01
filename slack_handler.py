"""
Slack Handler
Manages sending notifications to Slack when payments are complete
"""

import os
import logging
from typing import Optional

import aiohttp

logger = logging.getLogger(__name__)


class SlackHandler:
    """Handles Slack notifications"""
    
    def __init__(self):
        """Initialize Slack handler"""
        self.webhook_url = os.getenv("SLACK_WEBHOOK_URL")
        
        if not self.webhook_url:
            logger.warning("SLACK_WEBHOOK_URL not set - Slack notifications disabled")
        else:
            logger.info("Slack handler initialized")
    
    async def send_notification(self, message: str) -> bool:
        """
        Send a message to Slack
        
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
                "mrkdwn": True
            }
            
            async with aiohttp.ClientSession() as session:
                async with session.post(self.webhook_url, json=payload) as response:
                    if response.status == 200:
                        logger.info("Slack notification sent successfully")
                        return True
                    else:
                        logger.error(f"Slack API error: {response.status}")
                        return False
        
        except Exception as e:
            logger.error(f"Error sending Slack notification: {e}", exc_info=True)
            return False
    
    async def send_payment_complete_alert(
        self,
        customer_name: str,
        total_paid: float,
        total_amount: float
    ) -> bool:
        """
        Send a formatted payment completion alert to Slack
        
        Args:
            customer_name: Name of the customer
            total_paid: Total amount paid
            total_amount: Total contract amount
        
        Returns:
            True if successful, False otherwise
        """
        
        message = (
            f"✅ *Payment Complete*\n"
            f"Customer: {customer_name}\n"
            f"Amount Paid: ${total_paid:,.2f}\n"
            f"Total Amount: ${total_amount:,.2f}\n"
            f"Action: Ready to pause subscription in Stripe"
        )
        
        return await self.send_notification(message)

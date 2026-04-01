"""
Stripe Payment Automation - Main Webhook Server
Syncs Stripe payments to Google Sheets and sends Slack notifications
"""

import os
import json
import logging
from typing import Dict, Any
from datetime import datetime

import stripe
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import JSONResponse
import uvicorn

from sheets_handler_v2 import SheetsHandler
from slack_handler_v2 import SlackHandler

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Initialize FastAPI app
app = FastAPI(title="Stripe Payment Automation")

# Initialize handlers
sheets_handler = None
slack_handler = None

# Stripe configuration
stripe.api_key = os.getenv("STRIPE_API_KEY")
STRIPE_WEBHOOK_SECRET = os.getenv("STRIPE_WEBHOOK_SECRET")

if not stripe.api_key:
    logger.warning("STRIPE_API_KEY not set")
if not STRIPE_WEBHOOK_SECRET:
    logger.warning("STRIPE_WEBHOOK_SECRET not set")


@app.on_event("startup")
async def startup_event():
    """Initialize handlers on startup"""
    global sheets_handler, slack_handler
    
    try:
        sheets_handler = SheetsHandler()
        logger.info("Google Sheets handler initialized")
    except Exception as e:
        logger.error(f"Failed to initialize Google Sheets handler: {e}")
    
    try:
        slack_handler = SlackHandler()
        logger.info("Slack handler initialized")
    except Exception as e:
        logger.warning(f"Slack handler not fully initialized: {e}")


@app.get("/health")
async def health_check():
    """Health check endpoint"""
    return {
        "status": "healthy",
        "timestamp": datetime.utcnow().isoformat(),
        "sheets_ready": sheets_handler is not None,
        "slack_ready": slack_handler is not None
    }


@app.post("/webhook/stripe")
async def stripe_webhook(request: Request):
    """
    Stripe webhook endpoint
    Receives payment events and updates Google Sheets
    """
    
    # Get the raw body for signature verification
    body = await request.body()
    sig_header = request.headers.get("stripe-signature")
    
    if not sig_header:
        logger.error("Missing stripe-signature header")
        raise HTTPException(status_code=400, detail="Missing stripe-signature header")
    
    # Verify webhook signature
    try:
        event = stripe.Webhook.construct_event(
            body, sig_header, STRIPE_WEBHOOK_SECRET
        )
        logger.info(f"Webhook signature verified for event: {event['id']}")
    except ValueError as e:
        logger.error(f"Invalid payload: {e}")
        raise HTTPException(status_code=400, detail="Invalid payload")
    except stripe.error.SignatureVerificationError as e:
        logger.error(f"Invalid signature: {e}")
        raise HTTPException(status_code=400, detail="Invalid signature")
    
    # Handle different event types
    event_type = event.get("type")
    logger.info(f"Processing event type: {event_type}")
    
    try:
        if event_type == "charge.succeeded":
            await handle_charge_succeeded(event)
        elif event_type == "charge.failed":
            await handle_charge_failed(event)
        else:
            logger.info(f"Unhandled event type: {event_type}")
        
        return JSONResponse({"status": "success", "event_id": event["id"]})
    
    except Exception as e:
        logger.error(f"Error processing event {event['id']}: {e}", exc_info=True)
        # Still return 200 to prevent Stripe from retrying
        return JSONResponse(
            {"status": "error", "event_id": event["id"], "error": str(e)},
            status_code=200
        )


async def handle_charge_succeeded(event: Dict[str, Any]):
    """
    Handle charge.succeeded event
    Updates Google Sheets with payment information
    """
    
    charge = event.get("data", {}).get("object", {})
    
    # Extract payment information
    charge_id = charge.get("id")
    amount = charge.get("amount", 0) / 100  # Convert from cents to dollars
    customer_id = charge.get("customer")
    description = charge.get("description", "")
    metadata = charge.get("metadata", {})
    
    logger.info(f"Processing charge {charge_id}: ${amount} for customer {customer_id}")
    
    # Extract customer name from metadata or description
    customer_name = metadata.get("customer_name") or description
    
    if not customer_name:
        logger.warning(f"No customer name found in charge {charge_id}")
        return
    
    # Update Google Sheets
    if sheets_handler:
        try:
            payment_info = {
                "customer_name": customer_name,
                "amount": amount,
                "charge_id": charge_id,
                "timestamp": datetime.utcnow().isoformat()
            }
            
            result = await sheets_handler.update_payment(payment_info)
            
            if result:
                logger.info(f"Successfully updated sheet for {customer_name}")
                
                # Check if payment is complete and send Slack notification
                if result.get("payment_complete"):
                    await send_payment_complete_notification(result)
            else:
                logger.warning(f"Failed to update sheet for {customer_name}")
        
        except Exception as e:
            logger.error(f"Error updating sheet: {e}", exc_info=True)


async def handle_charge_failed(event: Dict[str, Any]):
    """
    Handle charge.failed event
    Logs failed charges for monitoring
    """
    
    charge = event.get("data", {}).get("object", {})
    charge_id = charge.get("id")
    failure_message = charge.get("failure_message", "Unknown error")
    
    logger.warning(f"Charge failed: {charge_id} - {failure_message}")


async def send_payment_complete_notification(payment_result: Dict[str, Any]):
    """
    Send Slack notification when payment is complete
    """
    
    if not slack_handler:
        logger.warning("Slack handler not available")
        return
    
    try:
        customer_name = payment_result.get("customer_name")
        total_paid = payment_result.get("total_paid")
        total_amount = payment_result.get("total_amount")
        charge_id = payment_result.get("charge_id", "")
        
        await slack_handler.send_payment_complete_alert(
            customer_name=customer_name,
            total_paid=total_paid,
            total_amount=total_amount,
            charge_id=charge_id
        )
        logger.info(f"Slack notification sent for {customer_name}")
    
    except Exception as e:
        logger.error(f"Error sending Slack notification: {e}", exc_info=True)


@app.post("/webhook/test")
async def test_webhook(request: Request):
    """
    Test webhook endpoint for debugging
    """
    
    body = await request.json()
    logger.info(f"Test webhook received: {json.dumps(body, indent=2)}")
    
    return JSONResponse({"status": "test received"})


if __name__ == "__main__":
    port = int(os.getenv("PORT", 8000))
    uvicorn.run(app, host="0.0.0.0", port=port)

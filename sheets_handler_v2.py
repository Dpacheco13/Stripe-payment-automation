"""
Enhanced Google Sheets Handler with Split Payment Aggregation
Manages reading and writing payment data with proper split payment handling
"""

import os
import logging
import asyncio
from typing import Dict, Any, Optional, List, Tuple
from datetime import datetime
import re

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

logger = logging.getLogger(__name__)

# Google Sheets API scope
SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]


class SheetsHandler:
    """Enhanced handler for Google Sheets with split payment support"""
    
    def __init__(self):
        """Initialize Google Sheets handler"""
        self.service = None
        self.spreadsheet_id = os.getenv("GOOGLE_SHEETS_ID")
        self.sheet_name = os.getenv("GOOGLE_SHEETS_NAME", "Overview")
        
        if not self.spreadsheet_id:
            raise ValueError("GOOGLE_SHEETS_ID environment variable not set")
        
        # Column configuration - adjust based on your sheet structure
        self.columns = {
            "name": 0,           # Column A
            "close_date": 1,     # Column B
            "type": 2,           # Column C
            "method": 3,         # Column D
            "paid": 4,           # Column E
            "total": 5,          # Column F
            "pending": 6,        # Column G
            "pif": 7,            # Column H
            "comment": 8         # Column I
        }
        
        self._authenticate()
    
    def _authenticate(self):
        """Authenticate with Google Sheets API"""
        
        creds = None
        
        # Load existing credentials if available
        if os.path.exists("token.json"):
            try:
                creds = Credentials.from_authorized_user_file("token.json", SCOPES)
            except Exception as e:
                logger.warning(f"Could not load existing token: {e}")
        
        # If no valid credentials, authenticate
        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                try:
                    creds.refresh(Request())
                except Exception as e:
                    logger.warning(f"Could not refresh token: {e}")
                    creds = None
            
            if not creds:
                try:
                    flow = InstalledAppFlow.from_client_secrets_file(
                        "credentials.json", SCOPES
                    )
                    creds = flow.run_local_server(port=0)
                except Exception as e:
                    logger.error(f"Authentication failed: {e}")
                    raise
            
            # Save credentials for next run
            try:
                with open("token.json", "w") as token:
                    token.write(creds.to_json())
            except Exception as e:
                logger.warning(f"Could not save token: {e}")
        
        self.service = build("sheets", "v4", credentials=creds)
        logger.info("Google Sheets authenticated successfully")
    
    async def update_payment(self, payment_info: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        Update payment information in Google Sheets with split payment support
        
        This method:
        1. Finds the customer row
        2. Gets current payment data
        3. Adds new payment to existing paid amount (split payment handling)
        4. Recalculates pending balance
        5. Updates PiF status if payment is complete
        6. Sends notification if payment is complete
        
        Args:
            payment_info: Dictionary with:
                - customer_name: Name of customer
                - amount: Payment amount
                - charge_id: Stripe charge ID
                - timestamp: Payment timestamp
        
        Returns:
            Dictionary with update result or None if failed
        """
        
        try:
            customer_name = payment_info.get("customer_name", "").strip()
            amount = float(payment_info.get("amount", 0))
            charge_id = payment_info.get("charge_id", "")
            
            if amount <= 0:
                logger.warning(f"Invalid payment amount: {amount}")
                return None
            
            if not customer_name:
                logger.warning("No customer name provided")
                return None
            
            logger.info(f"Processing payment for {customer_name}: ${amount:.2f}")
            
            # Find customer row
            customer_row = await self._find_customer_row(customer_name)
            
            if not customer_row:
                logger.warning(f"Customer '{customer_name}' not found in sheet")
                return None
            
            logger.info(f"Found customer {customer_name} at row {customer_row}")
            
            # Get current row data
            current_data = await self._get_row_data(customer_row)
            
            if not current_data:
                logger.warning(f"Could not read data for row {customer_row}")
                return None
            
            # Parse current values
            current_paid = self._parse_currency(current_data.get("paid", "$0"))
            total_amount = self._parse_currency(current_data.get("total", "$0"))
            
            logger.info(
                f"Current state - Paid: ${current_paid:.2f}, Total: ${total_amount:.2f}"
            )
            
            # Calculate new paid amount (ADD to existing - this handles split payments)
            new_paid = current_paid + amount
            
            # Prevent overpayment
            if new_paid > total_amount:
                logger.warning(
                    f"Payment would exceed total. Capping at total amount. "
                    f"Attempted: ${new_paid:.2f}, Total: ${total_amount:.2f}"
                )
                new_paid = total_amount
            
            # Calculate pending
            pending = max(0, total_amount - new_paid)
            
            # Determine if payment is complete
            payment_complete = (abs(new_paid - total_amount) < 0.01)  # Account for floating point
            pif_status = "YES" if payment_complete else "NO"
            
            logger.info(
                f"New state - Paid: ${new_paid:.2f}, Pending: ${pending:.2f}, PiF: {pif_status}"
            )
            
            # Update the sheet
            update_success = await self._update_row_data(
                customer_row,
                {
                    "paid": self._format_currency(new_paid),
                    "pending": self._format_currency(pending),
                    "pif": pif_status,
                    "comment": f"Updated {datetime.utcnow().strftime('%Y-%m-%d %H:%M')} - Charge: {charge_id}"
                }
            )
            
            if not update_success:
                logger.error("Failed to update row data")
                return None
            
            logger.info(
                f"Successfully updated {customer_name}: "
                f"Paid=${new_paid:.2f}, Pending=${pending:.2f}, PiF={pif_status}"
            )
            
            return {
                "customer_name": customer_name,
                "total_paid": new_paid,
                "total_amount": total_amount,
                "pending": pending,
                "payment_complete": payment_complete,
                "row": customer_row,
                "charge_id": charge_id
            }
        
        except Exception as e:
            logger.error(f"Error updating payment: {e}", exc_info=True)
            return None
    
    async def _find_customer_row(self, customer_name: str) -> Optional[int]:
        """
        Find the row number for a customer by name
        Searches column A (Name column) with case-insensitive matching
        
        Args:
            customer_name: Name of the customer to find
        
        Returns:
            Row number (1-indexed) or None if not found
        """
        
        try:
            # Read Name column (column A)
            range_name = f"{self.sheet_name}!A:A"
            
            result = self.service.spreadsheets().values().get(
                spreadsheetId=self.spreadsheet_id,
                range=range_name
            ).execute()
            
            values = result.get("values", [])
            
            if not values:
                logger.warning("No data found in Name column")
                return None
            
            # Search for customer name (case-insensitive, exact match)
            customer_lower = customer_name.lower().strip()
            
            for idx, row in enumerate(values, start=1):
                if row and len(row) > 0:
                    cell_value = row[0].lower().strip()
                    
                    # Try exact match first
                    if cell_value == customer_lower:
                        logger.info(f"Found exact match for {customer_name} at row {idx}")
                        return idx
                    
                    # Try partial match (in case of minor variations)
                    if customer_lower in cell_value or cell_value in customer_lower:
                        logger.info(f"Found partial match for {customer_name} at row {idx}")
                        return idx
            
            logger.warning(f"No match found for customer: {customer_name}")
            logger.debug(f"Available names in sheet: {[row[0] if row else '' for row in values[:10]]}")
            return None
        
        except HttpError as e:
            logger.error(f"Error finding customer row: {e}")
            return None
        except Exception as e:
            logger.error(f"Unexpected error finding customer row: {e}", exc_info=True)
            return None
    
    async def _get_row_data(self, row_number: int) -> Optional[Dict[str, str]]:
        """
        Get all data from a specific row
        
        Args:
            row_number: Row number (1-indexed)
        
        Returns:
            Dictionary with column names as keys and cell values as values
        """
        
        try:
            # Read the entire row
            range_name = f"{self.sheet_name}!{row_number}:{row_number}"
            
            result = self.service.spreadsheets().values().get(
                spreadsheetId=self.spreadsheet_id,
                range=range_name
            ).execute()
            
            values = result.get("values", [[]])[0] if result.get("values") else []
            
            # Map columns to values
            column_data = {}
            for col_name, col_idx in self.columns.items():
                column_data[col_name] = values[col_idx] if len(values) > col_idx else ""
            
            logger.debug(f"Row {row_number} data: {column_data}")
            return column_data
        
        except HttpError as e:
            logger.error(f"Error getting row data: {e}")
            return None
        except Exception as e:
            logger.error(f"Unexpected error getting row data: {e}", exc_info=True)
            return None
    
    async def _update_row_data(self, row_number: int, updates: Dict[str, str]) -> bool:
        """
        Update specific columns in a row
        
        Args:
            row_number: Row number (1-indexed)
            updates: Dictionary with column names and new values
        
        Returns:
            True if successful, False otherwise
        """
        
        try:
            # Column letter mapping
            column_letters = {
                "name": "A",
                "close_date": "B",
                "type": "C",
                "method": "D",
                "paid": "E",
                "total": "F",
                "pending": "G",
                "pif": "H",
                "comment": "I"
            }
            
            # Prepare update requests
            update_data = []
            
            for col_name, value in updates.items():
                if col_name in column_letters:
                    col_letter = column_letters[col_name]
                    range_name = f"{self.sheet_name}!{col_letter}{row_number}"
                    update_data.append({
                        "range": range_name,
                        "values": [[value]]
                    })
            
            if not update_data:
                logger.warning("No valid columns to update")
                return False
            
            # Perform batch update
            body = {"data": update_data, "valueInputOption": "RAW"}
            
            response = self.service.spreadsheets().values().batchUpdate(
                spreadsheetId=self.spreadsheet_id,
                body=body
            ).execute()
            
            logger.info(f"Updated row {row_number} with {len(update_data)} columns")
            return True
        
        except HttpError as e:
            logger.error(f"Error updating row data: {e}")
            return False
        except Exception as e:
            logger.error(f"Unexpected error updating row data: {e}", exc_info=True)
            return False
    
    @staticmethod
    def _parse_currency(value: str) -> float:
        """
        Parse currency string to float
        Handles formats like: $1,234.56, 1234.56, $1234.56
        
        Args:
            value: Currency string
        
        Returns:
            Float value
        """
        
        if not value or not isinstance(value, str):
            return 0.0
        
        try:
            # Remove $ and commas
            cleaned = value.replace("$", "").replace(",", "").strip()
            
            # Handle empty string
            if not cleaned:
                return 0.0
            
            return float(cleaned)
        except ValueError:
            logger.warning(f"Could not parse currency value: {value}")
            return 0.0
    
    @staticmethod
    def _format_currency(value: float) -> str:
        """
        Format float as currency string
        
        Args:
            value: Float value
        
        Returns:
            Formatted currency string like "$1,234.56"
        """
        
        return f"${value:,.2f}"

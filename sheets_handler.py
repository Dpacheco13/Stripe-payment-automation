"""
Google Sheets Handler
Manages reading and writing payment data to Google Sheets
"""

import os
import logging
from typing import Dict, Any, Optional, List
from datetime import datetime

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

logger = logging.getLogger(__name__)

# Google Sheets API scope
SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]


class SheetsHandler:
    """Handles all Google Sheets operations"""
    
    def __init__(self):
        """Initialize Google Sheets handler"""
        self.service = None
        self.spreadsheet_id = os.getenv("GOOGLE_SHEETS_ID")
        self.sheet_name = os.getenv("GOOGLE_SHEETS_NAME", "Overview")
        
        if not self.spreadsheet_id:
            raise ValueError("GOOGLE_SHEETS_ID environment variable not set")
        
        self._authenticate()
    
    def _authenticate(self):
        """Authenticate with Google Sheets API"""
        
        creds = None
        
        # Load existing credentials if available
        if os.path.exists("token.json"):
            creds = Credentials.from_authorized_user_file("token.json", SCOPES)
        
        # If no valid credentials, authenticate
        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                creds.refresh(Request())
            else:
                flow = InstalledAppFlow.from_client_secrets_file(
                    "credentials.json", SCOPES
                )
                creds = flow.run_local_server(port=0)
            
            # Save credentials for next run
            with open("token.json", "w") as token:
                token.write(creds.to_json())
        
        self.service = build("sheets", "v4", credentials=creds)
        logger.info("Google Sheets authenticated successfully")
    
    async def update_payment(self, payment_info: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        Update payment information in Google Sheets
        
        Args:
            payment_info: Dictionary with customer_name, amount, charge_id, timestamp
        
        Returns:
            Dictionary with update result and payment completion status
        """
        
        try:
            customer_name = payment_info.get("customer_name")
            amount = payment_info.get("amount", 0)
            
            logger.info(f"Updating payment for {customer_name}: ${amount}")
            
            # Find the customer row
            customer_row = await self._find_customer_row(customer_name)
            
            if not customer_row:
                logger.warning(f"Customer {customer_name} not found in sheet")
                return None
            
            # Get current payment data
            current_data = await self._get_row_data(customer_row)
            
            if not current_data:
                logger.warning(f"Could not read data for row {customer_row}")
                return None
            
            # Calculate new paid amount (add to existing)
            current_paid = self._parse_currency(current_data.get("paid", "$0"))
            new_paid = current_paid + amount
            total_amount = self._parse_currency(current_data.get("total", "$0"))
            
            # Calculate pending
            pending = max(0, total_amount - new_paid)
            
            # Determine if payment is complete
            payment_complete = (new_paid >= total_amount)
            pif_status = "YES" if payment_complete else "NO"
            
            # Update the sheet
            await self._update_row_data(
                customer_row,
                {
                    "paid": f"${new_paid:,.2f}",
                    "pending": f"${pending:,.2f}",
                    "pif": pif_status
                }
            )
            
            logger.info(
                f"Updated {customer_name}: Paid=${new_paid}, Pending=${pending}, PiF={pif_status}"
            )
            
            return {
                "customer_name": customer_name,
                "total_paid": new_paid,
                "total_amount": total_amount,
                "payment_complete": payment_complete,
                "row": customer_row
            }
        
        except Exception as e:
            logger.error(f"Error updating payment: {e}", exc_info=True)
            return None
    
    async def _find_customer_row(self, customer_name: str) -> Optional[int]:
        """
        Find the row number for a customer
        
        Args:
            customer_name: Name of the customer to find
        
        Returns:
            Row number (1-indexed) or None if not found
        """
        
        try:
            # Read all data from the sheet
            range_name = f"{self.sheet_name}!A:A"  # Read Name column
            result = self.service.spreadsheets().values().get(
                spreadsheetId=self.spreadsheet_id,
                range=range_name
            ).execute()
            
            values = result.get("values", [])
            
            # Search for customer name (case-insensitive, partial match)
            customer_lower = customer_name.lower()
            
            for idx, row in enumerate(values, start=1):
                if row and row[0].lower().strip() == customer_lower:
                    return idx
            
            logger.warning(f"Customer {customer_name} not found in column A")
            return None
        
        except HttpError as e:
            logger.error(f"Error finding customer row: {e}")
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
            
            values = result.get("values", [[]])[0]
            
            # Map columns to values
            # Assuming columns: Name, Close Date, Type, Method, Paid, Total, Pending, PiF, Comment
            column_map = {
                "name": values[0] if len(values) > 0 else "",
                "close_date": values[1] if len(values) > 1 else "",
                "type": values[2] if len(values) > 2 else "",
                "method": values[3] if len(values) > 3 else "",
                "paid": values[4] if len(values) > 4 else "$0",
                "total": values[5] if len(values) > 5 else "$0",
                "pending": values[6] if len(values) > 6 else "$0",
                "pif": values[7] if len(values) > 7 else "NO",
                "comment": values[8] if len(values) > 8 else ""
            }
            
            return column_map
        
        except HttpError as e:
            logger.error(f"Error getting row data: {e}")
            return None
    
    async def _update_row_data(self, row_number: int, updates: Dict[str, str]):
        """
        Update specific columns in a row
        
        Args:
            row_number: Row number (1-indexed)
            updates: Dictionary with column names and new values
        """
        
        try:
            # Map column names to column letters
            column_map = {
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
                if col_name in column_map:
                    col_letter = column_map[col_name]
                    range_name = f"{self.sheet_name}!{col_letter}{row_number}"
                    update_data.append({
                        "range": range_name,
                        "values": [[value]]
                    })
            
            if not update_data:
                logger.warning("No valid columns to update")
                return
            
            # Perform batch update
            body = {"data": update_data, "valueInputOption": "RAW"}
            
            self.service.spreadsheets().values().batchUpdate(
                spreadsheetId=self.spreadsheet_id,
                body=body
            ).execute()
            
            logger.info(f"Updated row {row_number} with {len(update_data)} columns")
        
        except HttpError as e:
            logger.error(f"Error updating row data: {e}")
    
    @staticmethod
    def _parse_currency(value: str) -> float:
        """
        Parse currency string to float
        
        Args:
            value: Currency string like "$1,234.56"
        
        Returns:
            Float value
        """
        
        if not value:
            return 0.0
        
        # Remove $ and commas, convert to float
        cleaned = value.replace("$", "").replace(",", "").strip()
        
        try:
            return float(cleaned)
        except ValueError:
            logger.warning(f"Could not parse currency value: {value}")
            return 0.0

# Stripe Payment Automation Setup Guide

This guide will walk you through setting up the automated payment tracking system that syncs your Stripe payments to Google Sheets and sends Slack notifications when a customer's payment is complete.

## System Overview

The automation system consists of a Python backend service that:
1. Listens for `charge.succeeded` events from Stripe
2. Extracts the customer name and payment amount
3. Finds the customer in your Google Sheet
4. Adds the new payment amount to their existing "Paid" total (handling split payments)
5. Recalculates their "Pending" balance
6. Updates the "PiF" (Paid in Full) status to "YES" if the balance is zero
7. Sends a Slack notification when a payment is complete so you can pause their subscription

## Prerequisites

Before starting, you will need:
- Access to your Stripe Dashboard
- Access to your Google Cloud Console
- Access to your Slack Workspace
- A server or hosting platform to run the Python application (e.g., Heroku, Render, DigitalOcean, or a local server with Docker)

## Step 1: Google Sheets API Setup

To allow the application to read and update your Google Sheet, you need to set up Google Cloud credentials.

1. Go to the [Google Cloud Console](https://console.cloud.google.com/)
2. Create a new project (e.g., "Payment Tracker Automation")
3. Navigate to **APIs & Services > Library** and enable the **Google Sheets API**
4. Go to **APIs & Services > OAuth consent screen** and configure it for "Internal" or "External" use
5. Go to **APIs & Services > Credentials**
6. Click **Create Credentials > OAuth client ID**
7. Select **Desktop app** as the application type and click Create
8. Download the JSON file and rename it to `credentials.json`
9. Place this file in the root directory of the application

## Step 2: Slack Webhook Setup

To receive notifications when a payment is complete, set up an Incoming Webhook in Slack.

1. Go to your Slack workspace settings
2. Navigate to **Apps > Manage apps** and search for "Incoming WebHooks"
3. Click **Add to Slack**
4. Choose the channel where you want to receive notifications (e.g., `#payments`)
5. Click **Add Incoming WebHooks integration**
6. Copy the **Webhook URL** provided

## Step 3: Application Configuration

Create a `.env` file in the root directory of the application with the following variables:

```env
# Stripe Configuration
STRIPE_API_KEY=sk_live_your_secret_key
STRIPE_WEBHOOK_SECRET=whsec_your_webhook_secret

# Google Sheets Configuration
GOOGLE_SHEETS_ID=1HFK_Ni02_lOxiiW9rpwCDUzJa2WewFHjdCdEInB1nlI
GOOGLE_SHEETS_NAME=March  # Change this each month or update the code to detect the current month

# Slack Configuration
SLACK_WEBHOOK_URL=https://hooks.slack.com/services/YOUR/WEBHOOK/URL
SLACK_CHANNEL=#payments

# Server Configuration
PORT=8000
```

## Step 4: First Run & Authentication

The first time you run the application, it needs to authenticate with Google.

1. Install dependencies: `pip install -r requirements.txt`
2. Run the application: `python main.py`
3. A browser window will open asking you to log in to your Google account and grant permission to access your Google Sheets
4. Once authorized, a `token.json` file will be created. This file allows the application to authenticate automatically in the future.

## Step 5: Stripe Webhook Setup

Once your application is running and accessible from the internet (e.g., via a domain or ngrok for local testing), configure Stripe to send events to it.

1. Go to the [Stripe Dashboard > Developers > Webhooks](https://dashboard.stripe.com/webhooks)
2. Click **Add endpoint**
3. Enter your application's URL followed by `/webhook/stripe` (e.g., `https://your-domain.com/webhook/stripe`)
4. Select the event `charge.succeeded`
5. Click **Add endpoint**
6. Reveal the **Signing secret** and update your `.env` file's `STRIPE_WEBHOOK_SECRET` variable
7. Restart your application to apply the new secret

## Important Notes on Usage

### Customer Matching
The system matches payments to rows in your Google Sheet by looking for the customer's name. It checks the Stripe charge's `metadata.customer_name` first, and falls back to the charge `description`. 

**For this to work reliably:**
Ensure that when you create a payment link or subscription in Stripe, you pass the customer's exact name (as it appears in column A of your sheet) in the metadata or description.

### Monthly Sheet Updates
Currently, the system is configured to update a specific sheet tab (e.g., "March"). When a new month begins, you will need to update the `GOOGLE_SHEETS_NAME` environment variable to point to the new month's tab (e.g., "April") and restart the application.

### Deployment
For production use, it is recommended to deploy this application using Docker. A `Dockerfile` and `docker-compose.yml` are included in the repository for easy deployment.

```bash
docker-compose up -d
```

This will run the application in the background and automatically restart it if it crashes.

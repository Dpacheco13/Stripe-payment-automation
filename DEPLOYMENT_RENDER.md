# Deployment Guide - Render

This guide will walk you through deploying the Stripe Payment Automation system to Render (free tier).

## Prerequisites

1. GitHub account (free)
2. Render account (free)
3. Your credentials ready:
   - Stripe API Key (restricted key with read access)
   - Stripe Webhook Secret
   - Google Sheets ID
   - Slack Webhook URL

## Step 1: Push Code to GitHub

1. Create a new repository on GitHub (e.g., `stripe-payment-automation`)
2. In your terminal, navigate to the project directory:
   ```bash
   cd /home/ubuntu/stripe_payment_automation
   ```

3. Add GitHub remote and push:
   ```bash
   git remote add origin https://github.com/YOUR_USERNAME/stripe-payment-automation.git
   git branch -M main
   git push -u origin main
   ```

## Step 2: Deploy to Render

1. Go to [render.com](https://render.com) and sign up (free)
2. Click **New +** and select **Web Service**
3. Connect your GitHub account and select the `stripe-payment-automation` repository
4. Fill in the deployment settings:
   - **Name**: `stripe-payment-automation`
   - **Runtime**: Python
   - **Build Command**: `pip install -r requirements.txt`
   - **Start Command**: `gunicorn main:app --bind 0.0.0.0:$PORT`
   - **Plan**: Free

5. Click **Create Web Service**

## Step 3: Add Environment Variables

Once the service is created:

1. Go to the **Environment** tab
2. Add the following environment variables:

| Key | Value |
|-----|-------|
| `STRIPE_API_KEY` | Your Stripe restricted API key |
| `STRIPE_WEBHOOK_SECRET` | Your Stripe webhook secret |
| `GOOGLE_SHEETS_ID` | `1HFK_Ni02_lOxiiW9rpwCDUzJa2WewFHjdCdEInB1nlI` |
| `GOOGLE_SHEETS_NAME` | `March` (or current month) |
| `SLACK_WEBHOOK_URL` | Your Slack webhook URL |
| `SLACK_CHANNEL` | `#payments` (or your channel) |

3. Click **Save Changes**

Render will automatically redeploy with the new environment variables.

## Step 4: Get Your Webhook URL

1. In Render, go to your service's **Settings** tab
2. Copy the **Render URL** (e.g., `https://stripe-payment-automation-xxxx.onrender.com`)
3. Your webhook endpoint will be: `https://stripe-payment-automation-xxxx.onrender.com/webhook/stripe`

## Step 5: Configure Stripe Webhooks

1. Go to [Stripe Dashboard > Developers > Webhooks](https://dashboard.stripe.com/webhooks)
2. Click **Add endpoint**
3. Paste your webhook URL: `https://stripe-payment-automation-xxxx.onrender.com/webhook/stripe`
4. Select event: **charge.succeeded**
5. Click **Add endpoint**
6. Copy the **Signing secret** and update your Render environment variable `STRIPE_WEBHOOK_SECRET`

## Step 6: Test It

1. Make a test payment in Stripe (use test mode if available)
2. Check your Google Sheet - it should update automatically
3. Check your Slack channel - you should get a notification when payment is complete

## Troubleshooting

**Service won't start?**
- Check the **Logs** tab in Render for error messages
- Verify all environment variables are set correctly

**Webhook not triggering?**
- Verify the webhook URL is correct in Stripe Dashboard
- Check Render logs for incoming requests

**Google Sheets not updating?**
- Make sure `GOOGLE_SHEETS_ID` is correct
- Verify the sheet name matches your `GOOGLE_SHEETS_NAME` variable

## Free Tier Limitations

- Service sleeps after 15 minutes of inactivity
- Wakes up instantly when Stripe sends a webhook
- Perfect for payment automation (webhooks wake it up)

## Next Steps

- Monitor the logs for the first few payments
- Once confirmed working, you can upgrade to a paid plan for always-on service ($7/month)
- Update `GOOGLE_SHEETS_NAME` each month to track new clients

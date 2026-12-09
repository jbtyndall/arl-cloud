# Enable OpenAI closed-weight models

Last updated: 2026-12-09

This guide shows how to enable OpenAI's closed-weight models in Amazon Bedrock in your ARL AWS GovCloud (US) account. These models need an extra approval that other Bedrock models don't. If you want any other model, including the open-weight gpt-oss models, use [Enable Bedrock models](enable-bedrock-models.md).

## Models covered

| Model | Marketplace listing |
|---|---|
| GPT-5.4 | [AWS GovCloud (US)] OpenAI GPT-5.4 (Amazon Bedrock Edition) |
| GPT-5.6 Luna | [AWS GovCloud (US)] OpenAI GPT-5.6 Luna (Amazon Bedrock Edition) |
| GPT-5.6 Terra | [AWS GovCloud (US)] OpenAI GPT-5.6 Terra (Amazon Bedrock Edition) |

Closed-weight means OpenAI doesn't publish the model's weights, unlike its open-weight gpt-oss models. If OpenAI releases new closed-weight models in GovCloud, such as GPT-6, they follow the same process in this guide. [TBD: confirm with OpenAI and AWS before this sentence goes live.]

## Why these models are different

OpenAI sells these models in GovCloud directly, through a limited AWS Marketplace listing. OpenAI must approve your commercial account before GovCloud can see the model agreement. Until it does, accepting the agreement or running the model in the commercial account has no effect in GovCloud, and Model access shows this error however many times you retry:

> The GovCloud account `<account ID>` cannot perform this operation. You must use your associated standard AWS account to establish a model access agreement or view the EULA in either us-east-1 or us-west-2 regions

Billing for these models runs through AWS Marketplace and not through normal AWS charges. Check with your project's budget owner before you start.

## Prerequisites

- An ARL AWS GovCloud account and its linked commercial account. [TBD: how a project finds its linked commercial account.]
- The 12-digit ID of the commercial account (not the GovCloud account). OpenAI approves the commercial account.
- Approval from your project's budget owner for Marketplace billing.

## Step 1: Get OpenAI's approval

Email OpenAI's Government team to request enrollment. You can use this template.

**To:** awsgovcloud-inbox@openai.com

**Subject:** [Division] (The Applied Research Laboratory at The Pennsylvania State University): Request to enroll in OpenAI Marketplace offer in AWS GovCloud (US)

```
I am providing consent to be enrolled in a new Marketplace offer from OpenAI in the AWS Marketplace.

Affected AWS account IDs (commercial accounts):
[Commercial account ID]

Specifically, we need access to [Models].

Use case: [Use case]
End users: [End users]

Thanks,
[Name]
```

Replace the six bracketed parts with your own information:

- **Division:** your division name.
- **Commercial account ID:** the 12-digit ID of your commercial AWS account (not your GovCloud account).
- **Models:** the models you need.
- **Use case:** a short, general description. Don't include CUI, export-controlled details, or anything ARL or your sponsor considers sensitive.
- **End users:** the general group who will use the models, such as your project team or ARL staff. Don't name specific people.
- **Name:** your name.

A representative from OpenAI will respond to your request and may ask for additional details. Reply to them directly. Once OpenAI approves your request, they'll reply to the email address you sent from, and you can continue to step 2.

**Note:** You can't see the approval in AWS, so you have to wait for OpenAI's reply. It may take several days. [TBD: total days from request to approval in our case.]

## Step 2: Subscribe in the commercial account

OpenAI's approval email lists one AWS Marketplace listing for each model you requested, for example:

- [AWS GovCloud (US)] OpenAI GPT-5.4 (Amazon Bedrock Edition)
- [AWS GovCloud (US)] OpenAI GPT-5.6 Luna (Amazon Bedrock Edition)
- [AWS GovCloud (US)] OpenAI GPT-5.6 Terra (Amazon Bedrock Edition)

Each name is a link to that listing's page in AWS Marketplace. Use the links. These listings don't show up when you search for the name in the AWS console, and they aren't the same as the model agreement you accept in the commercial playground. Accepting that agreement doesn't subscribe you to the GovCloud listing.

1. Sign in to your commercial account in a browser. The link opens in whichever account you're signed in to, so check that it isn't your GovCloud account.
2. Open the first link in OpenAI's email. The listing page opens. Choose **View purchase options**.

   ![The AWS Marketplace listing for GPT-5.4, with the View purchase options button.](images/openai-gpt-54-marketplace-listing.png)

3. On the **Subscribe** page, check that the product name matches the model you want and that the offer shows **Available for purchase**.

   ![The Subscribe page showing the product details and the offer summary.](images/openai-gpt-54-marketplace-subscribe-offer.png)

4. Scroll down to **Deployment contact information**. AWS fills it in from your account details. Check it, and edit it if needed. OpenAI can use it to contact you about the product. Choose **Subscribe**.

   ![The deployment contact information section with the Subscribe button.](images/openai-gpt-54-marketplace-subscribe-contact.png)

5. The purchase confirmation page shows **You've successfully purchased** the listing, and the agreement status is **Active**.

   ![The purchase confirmation page showing an active agreement.](images/openai-gpt-54-marketplace-purchase-confirmation.png)

6. Repeat for each listing in the email.

**Note:** You don't need to choose **Set up your account**. The subscription is all GovCloud needs.

## Step 3: Enable the model in GovCloud

1. Wait for GovCloud to see the subscription. This can take up to an hour. You won't get a notification, so check the **Model access** page every 10 to 15 minutes.
2. Sign in to your GovCloud account and open Amazon Bedrock in `us-gov-west-1`.
3. Reload the **Model access** page. Don't reuse a page you opened earlier, because it keeps showing the old status.
4. Choose **Modify model access**, select the model, and submit.

[TBD: screenshot of the Model access page with GPT-5.4 enabled.]

If the page still shows the error after more than an hour, see [Troubleshooting](troubleshooting.md).

## Step 4: Verify

Open the Bedrock playground in `us-gov-west-1`, select the model, and send a prompt. [TBD: screenshot of a completion, and a sample response.]

To call the model from code, see [Create a Bedrock API key](create-bedrock-api-key.md). In GovCloud, these models use the `bedrock-mantle` endpoint, or an inference profile with the `us-gov.` prefix (for example `us-gov.openai.gpt-5.6-luna`) on `bedrock-runtime`. Your IAM identity needs `bedrock:InvokeModel` on your account's default Bedrock project. These details come from AWS's model cards, and they haven't been verified in an ARL account yet.

## Troubleshooting

| Symptom | Cause and fix |
|---|---|
| Model access shows "...You must use your associated standard AWS account..." after you subscribed | OpenAI hasn't approved your commercial account, or the subscription isn't the GovCloud listing. Check that you have OpenAI's confirmation email, then repeat step 2 with the GovCloud listing. |
| The model refuses to run in the commercial account with a data retention message | [TBD: confirm the fix and whether it applies to these models.] |

## Additional resources

- [OpenAI listing in AWS Marketplace](https://aws.amazon.com/marketplace/pp/prodview-lmbk4sopcjyi4)
- [Amazon Bedrock in AWS GovCloud (US)](https://docs.aws.amazon.com/govcloud-us/latest/UserGuide/govcloud-bedrock.html)

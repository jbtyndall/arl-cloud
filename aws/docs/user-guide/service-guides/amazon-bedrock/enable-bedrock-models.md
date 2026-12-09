# Enable Bedrock models

Last updated: 2026-12-09

This guide shows how to enable a model in Amazon Bedrock in your ARL AWS GovCloud (US) account. It applies to Anthropic Claude, Amazon Nova and Titan, Meta Llama, NVIDIA Nemotron, xAI Grok, and OpenAI gpt-oss. For OpenAI's closed-weight models (currently GPT-5.4 and GPT-5.6), which need OpenAI's approval first, see [Enable OpenAI closed-weight models](enable-openai-closed-weight-models.md).

You'll use the commercial AWS account linked to your GovCloud account to create the model agreement, then enable the model in GovCloud. For background, see the [Amazon Bedrock overview](README.md).

## Prerequisites

- Access to your project's ARL AWS GovCloud account through Kion, with permission to manage Bedrock model access. If you don't have access yet, ask your project's technical point of contact to request it through the ITS Service Desk.
- Access to the linked commercial account. Submit an ITS Service Desk ticket that names your GovCloud project and says you need the linked commercial account to enable Bedrock models. ITS replies with a sign-in link. [TBD: confirm the current process and the link format.]
- A model from the [Available models](README.md#available-models) list. Don't enable Claude Fable.

## Step 1: Create the agreement in the commercial account

AWS creates the model agreement in the commercial account.

1. Sign in to the linked commercial account and open Amazon Bedrock in `us-east-1` or `us-west-2`.
2. If you're enabling an Anthropic model for the first time in this account, AWS asks you to submit use case details first. Enter the organization name and a short, general description of your use case, and submit. [TBD: screenshot of the form, and confirm the fields.] Approval is usually quick. You only do this once per commercial account.
3. Open the **Chat / Text playground** and select the model.
4. Send any prompt, such as "Hello".

When the model replies, the agreement exists. [TBD: screenshot of the playground reply, account IDs masked.]

## Step 2: Enable the model in GovCloud

> **Note**: It may take several minutes for the commercial agreement to sync to GovCloud. Please wait a few minutes before performing these steps. If you already had a GovCloud Bedrock console open, you may need to reload the page.

1. Sign in to your GovCloud account and verify you're in the US-Gov-West (`us-gov-west-1`) region.
2. Open the **Amazon Bedrock** console.
3. Under **Configure and learn**, choose **Model access**.
4. Find the model you want to enable, and choose **Available to request**, then **Request model access**.
5. Ensure your model is selected on the **Edit model access** page, then choose **Next**.
6. Review the Terms, then choose **Submit**.

The model's status changes to enabled.

## Step 3: Verify

Open the Bedrock playground in `us-gov-west-1` and send a prompt to the model. If you have the AWS CLI configured, you can also check the status from a terminal:

```bash
aws bedrock get-foundation-model-availability --model-id anthropic.claude-sonnet-5-5 --region us-gov-west-1
```

A model that is ready to use shows `AVAILABLE` for `agreementAvailability` and `entitlementAvailability`.

## Troubleshooting

| Symptom | Cause and fix |
|---|---|
| Model access shows "The GovCloud account ... cannot perform this operation. You must use your associated standard AWS account..." | GovCloud doesn't see the agreement yet. Complete step 1, wait a minute, and reload the page. If the model is an OpenAI closed-weight model, see [Enable OpenAI closed-weight models](enable-openai-closed-weight-models.md). |

## Next steps

- [Create a Bedrock API key](create-bedrock-api-key.md) to call the model from your code.

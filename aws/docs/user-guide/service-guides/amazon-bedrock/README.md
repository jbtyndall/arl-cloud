# Amazon Bedrock

Last updated: 2026-12-09

## Overview

Amazon Bedrock gives you API access to foundation models, such as Anthropic Claude and OpenAI GPT, from your ARL AWS GovCloud (US) account. Requests and responses stay inside ARL's GovCloud environment, so you can use these models with unclassified and CUI data, within your project's compliance requirements.

Bedrock in GovCloud works like Bedrock in the standard AWS Regions, with one difference in how you get access to a model. AWS doesn't let you accept a model's license agreement in GovCloud. You accept it in a commercial AWS account linked to your GovCloud account (the error messages call it a "standard" account), and GovCloud picks it up. You then enable the model in your GovCloud account and call it from your code in `us-gov-west-1`.

![Bedrock model access: the agreement lives in the linked commercial account and syncs to your GovCloud account, where your application invokes the model. OpenAI's closed-weight models also need OpenAI's approval of the commercial account.](bedrock-model-access.png)

### Available models

Bedrock in `us-gov-west-1` offers the models below. Each name links to its AWS model card, which lists GovCloud pricing and regions. Availability changes as AWS adds and retires models, so check the **Model access** page for the current list. AWS also publishes [regional availability by model](https://docs.aws.amazon.com/bedrock/latest/userguide/models-region-compatibility.html) and the [FedRAMP and DoD IL4/IL5 status of Bedrock models](https://aws.amazon.com/compliance/services-in-scope/FedRAMP/amazon-bedrock-models/).

> **Important:** At this time, Claude Fable is not approved for use. Fable requires sending your prompts and data to AWS or Anthropic for review, which ARL's and most sponsors' data handling requirements do not allow. Fable still appears on the Model access page, but do not enable it. Use another Claude model, such as Sonnet 5.5 or Opus 5.5.

| Provider | Models | Access |
|---|---|---|
| Anthropic | [Claude Opus 5.5](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-anthropic-claude-opus-5-5.html), [Opus 5](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-anthropic-claude-opus-5.html), [Opus 4.8](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-anthropic-claude-opus-4-8.html), [Sonnet 5.5](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-anthropic-claude-sonnet-5-5.html), [Sonnet 5](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-anthropic-claude-sonnet-5.html), [Sonnet 4.5](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-anthropic-claude-sonnet-4-5.html), [Haiku 5.5](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-anthropic-claude-haiku-5-5.html) | Self-service. Usually ready in minutes. |
| OpenAI | [gpt-oss-120b](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-openai-gpt-oss-120b.html), [gpt-oss-20b](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-openai-gpt-oss-20b.html) | Self-service. Usually ready in minutes. |
| OpenAI | [GPT-5.4](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-openai-gpt-54.html), [GPT-5.6 Luna](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-openai-gpt-56-luna.html), [GPT-5.6 Terra](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-openai-gpt-56-terra.html) | Requires OpenAI's approval of your commercial account first. Approval can take several days. |
| Amazon | [Nova Pro](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-amazon-nova-pro.html), [Nova Lite](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-amazon-nova-lite.html), [Nova Micro](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-amazon-nova-micro.html), [Nova Multimodal Embeddings](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-amazon-amazon-nova-multimodal-embeddings.html), [Titan Text Embeddings V2](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-amazon-titan-text-embeddings-v2.html) | Self-service. Usually ready in minutes. |
| Meta | [Llama 3 70B Instruct](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-meta-llama-3-70b-instruct.html), [Llama 3 8B Instruct](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-meta-llama-3-8b-instruct.html) | Self-service. Usually ready in minutes. |
| NVIDIA | [Nemotron 3 Super 120B](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-nvidia-nemotron-super-3-120b.html), [Nemotron Nano 3 30B](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-nvidia-nemotron-nano-3-30b.html), [Nemotron Nano 12B v2 VL](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-nvidia-nvidia-nemotron-nano-12b-v2-vl-bf16.html), [Nemotron Nano 9B v2](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-nvidia-nvidia-nemotron-nano-9b-v2.html) | Self-service. Usually ready in minutes. |
| xAI | [Grok 4.7](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-xai-grok-4-7.html), [Grok 4.6](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-xai-grok-4-6.html) | Self-service. Usually ready in minutes. |

OpenAI sells its closed-weight models (currently GPT-5.4 and GPT-5.6) in GovCloud directly through a limited [AWS Marketplace listing](https://aws.amazon.com/marketplace/pp/prodview-lmbk4sopcjyi4). The open-weight gpt-oss models aren't affected. Accepting the agreement in your commercial account isn't enough for these models. Until OpenAI approves the account, Model access shows the following error for every attempt, and retrying doesn't help:

> The GovCloud account `<account ID>` cannot perform this operation. You must use your associated standard AWS account to establish a model access agreement or view the EULA in either us-east-1 or us-west-2 regions

## Get started

1. **Confirm your accounts.** You need an ARL AWS GovCloud account and its linked commercial AWS account. [TBD: how a project finds its linked commercial account.]
2. **Check billing (OpenAI closed-weight models only).** These models are billed through AWS Marketplace and not through normal AWS charges. Check with your project's budget owner before you enroll.
3. **Enable the models you need.**
   - Most models: [Enable Bedrock models](enable-bedrock-models.md)
   - OpenAI closed-weight models (GPT-5.4 and GPT-5.6): [Enable OpenAI closed-weight models](enable-openai-closed-weight-models.md)
4. **Call a model from your code.** [Create a Bedrock API key](create-bedrock-api-key.md), or use an IAM role if your application runs in AWS.

If something fails, see [Troubleshooting](troubleshooting.md).

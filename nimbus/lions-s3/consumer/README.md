# LIONS consumer: developer notes

Last updated: 2026-12-23

This file is for the person who changes the code. Operators use `../README.md`. Design and decisions are in `../proposed-design.md`.

## Layout

| Path | Content |
|---|---|
| `lions-storage.yaml` | Storage stack: the landing bucket, its policy, and the incomplete upload rule |
| `lions-consumer.yaml` | Consumer stack: functions, schedule, secret, alarms, dashboard |
| `lambda/` | The consumer function. Entry point is `handler.lambda_handler` |
| `notifier/` | The notifier function. Entry point is `alert_handler.lambda_handler`. Email layouts are in `notifier/templates/` |
| `tests/` | Unit tests |

The two function folders are separate packages. The notifier does not import anything from `lambda/`. The only link between them is the log format below.

The consumer code is generic. It copies files from a source (a queue, a bucket, and a secret) to a destination bucket. Only `lions-consumer.yaml` and the wording in `notifier/alert_content.py` say "LIONS".

## Libraries

| Library | Used for | Package |
|---|---|---|
| `aws-lambda-powertools` | JSON logs, CloudWatch metrics, and the S3 event type | Both functions |
| `jinja2` | The HTML and text email layouts | Notifier |
| `tzdata` | Time zone data for `zoneinfo`, because the Lambda image may not include it | Notifier |

Each function folder has a `requirements.txt`. Install the libraries into the folder before you package it. See "Deploy" in `../README.md`. The installed libraries are ignored by Git.

## Run the tests

Install the libraries on your workstation once.

```
python -m pip install aws-lambda-powertools jinja2 tzdata
```

Run from the root of the repository.

```
python -m unittest discover -s nimbus/lions-s3/consumer/tests
```

The tests need `boto3` and `botocore`. Do not run Python with `-I`, because it hides them.

Check the templates:

```
cfn-lint nimbus/lions-s3/consumer/lions-consumer.yaml nimbus/lions-s3/consumer/lions-storage.yaml
```

The warning `W3002` on the two `Code:` lines is expected. It means the template needs `aws cloudformation package`.

## Log format

The consumer writes one JSON object on each log line. Powertools sets the fields `level`, `location`, `timestamp`, and `service`. The field `message` names the event. The notifier reads these fields by name. The event names are in `lambda/log_events.py`. The notifier repeats them in `notifier/alert_log_reader.py`. `tests/test_log_contract.py` fails if the two lists differ.

| `message` | Level | Fields | Meaning |
|---|---|---|---|
| `run_started` | INFO | `queue_depth` | A run began. The queue held this many messages |
| `run_finished` | INFO | `files_saved`, `files_skipped`, `messages_failed`, `test_messages`, `messages_deleted`, `oldest_message_age_seconds`, `dead_letter_messages` | A run ended. The totals. The age is null when the run received no message |
| `file_saved` | INFO | `key`, `version`, `bytes`, `destination_bucket` | A file was saved |
| `file_skipped` | INFO | `key`, `version`, `reason` | A file was not needed. The destination has the same or a newer version |
| `test_message_deleted` | INFO | `message_id` | An `s3:TestEvent` message was deleted |
| `message_near_dead_letter_limit` | WARNING | `message_id`, `receive_count` | One more failed try and the source moves the message to its dead-letter queue |
| `message_failed` | ERROR | `message_id`, `receive_count`, `category`, `error`, `key`, `version` | A message failed. It stays in the queue, except for a dead-letter message whose file the source no longer has |
| `dead_letter_message_deleted` | INFO | `message_id`, `reason` | A dead-letter message was deleted. The reason is `copied` or `source_file_missing` |
| `dead_letter_check_failed` | ERROR | `category`, `error` | The dead-letter queue could not be read. The run continued. It counts in `MessagesFailed` |
| `run_failed` | ERROR | `category`, `error` | The whole run failed. No file is named |
| `run_stopped_every_message_failed` | WARNING | `messages_failed` | Every message in a batch failed. The run received no more |
| `delete_message_failed` | ERROR | `entry_id`, `code` | The queue did not delete a message |

`category` is one of `source_key_rejected`, `source_unreachable`, `destination_denied`, `source_file_missing`, or `other`.

The metrics are in CloudWatch Embedded Metric Format, written by Powertools. The names are `FilesSaved`, `FilesSkipped`, `MessagesFailed`, `QueueDepth`, `MessageAgeSecondsMax`, and `KeyAgeDays`. They have the dimension `service`, set to `<ResourcePrefix>-consumer`. `KeyAgeDays` is the days since the secret value was last saved (the `CreatedDate` that Secrets Manager returns). It measures when Nimbus installed the key, not when LIONS made it.

### Change a log field

1. Change the `logger` calls in `lambda/`. Use a name from `log_events.py`.
2. Change `notifier/alert_log_reader.py` if the notifier reads the field or the event.
3. Change the table above.
4. Run the tests. `tests/test_log_contract.py` fails if the consumer and the notifier disagree.
5. Test a changed filter pattern with AWS. This command is read-only and prints the lines that match. Get the pattern from `HISTORY_FILTER_PATTERN` in `notifier/alert_log_reader.py`.

```
aws logs test-metric-filter --profile <profile> --region us-gov-west-1 --filter-pattern '<pattern>' --log-event-messages '<sample line>'
```

## Settings

The consumer reads its settings from environment variables that the stack sets (see `lambda/settings.py`). The notifier does the same (see `notifier/alert_settings.py`). The notifier windows, such as the 3-day log lookback, are plain environment variables in `lions-consumer.yaml`. Change them there.

## Behavior to know

- An invoke event with `max_messages` limits how many messages a run receives. Scheduled events have no limit.
- The consumer receives a new batch only when at least 320 seconds remain (300 plus the 20-second poll). A message that cannot finish uses up one of its tries.
- A run stops when every message in a batch fails. `run_finished` is still written.
- The source S3 client uses the regional hostname in `us-east-1`. The firewall rule allows only that name. `tests/test_handler.py` checks it.
- The destination key is the source key. The consumer stores the source version and modified time as object metadata. It skips a file when the destination copy has the same or a newer modified time.
- The consumer never calls `DeleteObject` on the source bucket.
- Each run without `max_messages` first takes up to 10 dead-letter messages. It hides them for 900 seconds.
- A file counts as missing only when `get_object` returns `NoSuchKey` or `NoSuchVersion`. A missing bucket or a denied read does not delete a message.
- `MessagesFailed` counts failed messages, not files.
- A change to `lions-storage.yaml` that replaces the bucket does not delete the old one. The bucket has `Retain`.
- A failed alert email raises an error after all records are tried. Lambda then retries the SNS event. SNS delivers one record per call, so a retry repeats only the email that failed.

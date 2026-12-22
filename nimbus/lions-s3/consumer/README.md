# LIONS consumer: developer notes

Last updated: 2026-12-22

This file is for the person who changes the code. Operators use `../README.md`. Design and decisions are in `../proposed-design.md`.

## Layout

| Path | Content |
|---|---|
| `lions-storage.yaml` | Storage stack: the landing bucket and its policy |
| `lions-consumer.yaml` | Consumer stack: functions, schedule, secret, alarms, dashboard |
| `lambda/` | The consumer function. Entry point is `handler.lambda_handler` |
| `notifier/` | The notifier function. Entry point is `alert_handler.lambda_handler` |
| `tests/` | Unit tests |

The two function folders are separate packages. The notifier does not import anything from `lambda/`. The only link between them is the log format below.

## Run the tests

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

The consumer writes one JSON object on each log line. The field `action` names the event. The notifier reads these fields by name. `lambda/structured_log.py` writes them. `notifier/alert_log_reader.py` reads them.

| `action` | Level | Fields | Meaning |
|---|---|---|---|
| `run_start` | INFO | `queue_depth` | A run began. The queue held this many messages |
| `run_end` | INFO | `saved`, `skipped`, `failed`, `test_messages`, `deleted` | A run ended. The totals |
| `create` | INFO | `key`, `version`, `bytes`, `landing_bucket` | A file was saved |
| `skip` | INFO | `key`, `version`, `reason` | A file was not needed. The landing bucket has the same or a newer version |
| `test_message` | INFO | `message_id` | An `s3:TestEvent` message was deleted |
| `near_dead_letter` | WARNING | `message_id`, `receive_count` | A message was received 4 times. One more try and LIONS takes it |
| `copy_failed` | ERROR | `message_id`, `receive_count`, `category`, `error`, `key`, `version` | A message failed. It stays in the queue |
| `run_failed` | ERROR | `category`, `error` | The whole run failed. No file is named |
| `delete_message_failed` | ERROR | `id`, `code` | SQS did not delete a message |

`category` is one of `key_rejected`, `partner_unreachable`, `landing_denied`, or `other`.

The metrics line is a separate JSON object in CloudWatch Embedded Metric Format. It has the fields `FilesSaved`, `FilesSkipped`, `FilesFailed`, `QueueDepth`, `MessageAgeSecondsMax`, and `KeyAgeDays`. `KeyAgeDays` is the days since the secret value was last saved (the `CreatedDate` that Secrets Manager returns). It measures when Nimbus installed the key, not when LIONS made it.

### Change a log field

1. Change `structured_log` calls in `lambda/`.
2. Change `notifier/alert_log_reader.py`. Its `FILTER_PATTERN` must name the same `action` values.
3. Change the table above.
4. Run the tests. `tests/test_log_contract.py` fails if the consumer and the notifier disagree.
5. Test a changed `FILTER_PATTERN` with AWS. This command is read-only and prints the lines that match.

```
aws logs test-metric-filter --profile <profile> --region us-gov-west-1 --filter-pattern '<pattern>' --log-event-messages '<sample line>'
```

## Behavior that is easy to miss

- The consumer receives a new batch only when at least 300 seconds remain. A message that cannot finish uses up one of its 5 tries.
- The landing key is the LIONS key. The consumer stores the source version and modified time as object metadata. It skips a file when the landing copy has the same or a newer modified time.
- The consumer never calls `DeleteObject` on the LIONS bucket.
- `FilesFailed` counts failed messages, not files.
- A change to `lions-storage.yaml` that replaces the bucket does not delete the old one. The bucket has `Retain`.

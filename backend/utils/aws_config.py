import os
import boto3

AWS_REGION = os.environ.get("AWS_REGION", "us-east-1")
S3_BUCKET = os.environ.get("S3_BUCKET", "")
DYNAMODB_TABLE = os.environ.get("DYNAMODB_TABLE", "TranslationHistory")
TRANSLATE_ROLE_ARN = os.environ.get("TRANSLATE_ROLE_ARN", "")

dynamodb = boto3.resource(
    "dynamodb",
    region_name=AWS_REGION
)

s3 = boto3.client(
    "s3",
    region_name=AWS_REGION
)

history_table = dynamodb.Table(DYNAMODB_TABLE)
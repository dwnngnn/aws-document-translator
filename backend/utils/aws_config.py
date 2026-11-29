
import boto3
import os


AWS_REGION = os.getenv("AWS_REGION", "us-east-1")
S3_BUCKET_NAME = os.getenv("S3_BUCKET_NAME", "")
DYNAMODB_TABLE_NAME = os.getenv("DYNAMODB_TABLE_NAME", "TranslationHistory"
)


dynamodb = boto3.resource("dynamodb", region_name=AWS_REGION)

s3 = boto3.client("s3", region_name=AWS_REGION)


def get_history_table(): 
    return dynamodb.Table(DYNAMODB_TABLE_NAME)

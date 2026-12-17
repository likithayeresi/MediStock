"""
aws_setup.py
------------
Run this script once when setting up AWS DynamoDB and Amazon S3 for MediStock.
It safely creates:
1. DynamoDB table: MediStock_Users      (Partition key: username)
2. DynamoDB table: MediStock_Medicines  (Partition key: medicine_id)
3. DynamoDB table: MediStock_Alerts     (Partition key: alert_id)
4. Amazon S3 bucket (if USE_AWS_S3=True)

Usage:
    python aws_setup.py
"""

import boto3
from botocore.exceptions import ClientError

from config import Config


def _get_boto_kwargs():
    kwargs = {"region_name": Config.AWS_REGION}
    if Config.AWS_ACCESS_KEY_ID and Config.AWS_SECRET_ACCESS_KEY:
        kwargs["aws_access_key_id"] = Config.AWS_ACCESS_KEY_ID
        kwargs["aws_secret_access_key"] = Config.AWS_SECRET_ACCESS_KEY
    return kwargs


def create_dynamodb_table(dynamodb_client, table_name, key_name):
    """Create a pay-per-request DynamoDB table if it does not already exist."""
    try:
        dynamodb_client.describe_table(TableName=table_name)
        print(f"[OK] DynamoDB table '{table_name}' already exists.")
    except ClientError as exc:
        if exc.response["Error"]["Code"] != "ResourceNotFoundException":
            raise
        print(f"[Creating] DynamoDB table '{table_name}'...")
        dynamodb_client.create_table(
            TableName=table_name,
            KeySchema=[{"AttributeName": key_name, "KeyType": "HASH"}],
            AttributeDefinitions=[{"AttributeName": key_name, "AttributeType": "S"}],
            BillingMode="PAY_PER_REQUEST",
        )
        waiter = dynamodb_client.get_waiter("table_exists")
        waiter.wait(TableName=table_name)
        print(f"[OK] DynamoDB table '{table_name}' is active.")


def create_s3_bucket(s3_client, bucket_name):
    """Create the S3 bucket for storing exported CSV reports."""
    try:
        s3_client.head_bucket(Bucket=bucket_name)
        print(f"[OK] S3 bucket '{bucket_name}' already exists.")
    except ClientError:
        print(f"[Creating] S3 bucket '{bucket_name}'...")
        if Config.AWS_REGION == "us-east-1":
            s3_client.create_bucket(Bucket=bucket_name)
        else:
            s3_client.create_bucket(
                Bucket=bucket_name,
                CreateBucketConfiguration={"LocationConstraint": Config.AWS_REGION},
            )
        print(f"[OK] S3 bucket '{bucket_name}' created.")


def main():
    kwargs = _get_boto_kwargs()
    dynamodb_kwargs = dict(kwargs)
    if Config.DYNAMODB_ENDPOINT_URL:
        dynamodb_kwargs["endpoint_url"] = Config.DYNAMODB_ENDPOINT_URL

    dynamodb_client = boto3.client("dynamodb", **dynamodb_kwargs)

    create_dynamodb_table(dynamodb_client, Config.DYNAMODB_USERS_TABLE, "username")
    create_dynamodb_table(dynamodb_client, Config.DYNAMODB_MEDICINES_TABLE, "medicine_id")
    create_dynamodb_table(dynamodb_client, "MediStock_Alerts", "alert_id")

    if Config.USE_AWS_S3:
        s3_client = boto3.client("s3", **kwargs)
        create_s3_bucket(s3_client, Config.S3_BUCKET_NAME)
    else:
        print("[Skipped] USE_AWS_S3 is False; skipping S3 bucket creation.")

    print("\nAWS setup complete!")


if __name__ == "__main__":
    main()

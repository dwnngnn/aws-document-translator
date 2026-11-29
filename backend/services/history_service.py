
from boto3.dynamodb.conditions import Key
from utils.aws_config import get_history_table


class HistoryService:
    def __init__(self):
        self.table = get_history_table()

    def save_history(self, data):
        return self.table.put_item(Item=data)

    def get_history(self, user_id):
        response = self.table.query(
            KeyConditionExpression=Key("user_id").eq(user_id)
        )
        return response.get("Items", [])

    def get_history_item(self, user_id, request_id):
        response = self.table.get_item(
            Key={
                "user_id": user_id,
                "request_id": request_id
            }
        )
        return response.get("Item")

    def update_history(self, user_id, request_id, data):
        if not data:
            raise ValueError("Update data cannot be empty")

        update_parts = []
        expression_values = {}
        expression_names = {}

        for key, value in data.items():
            update_parts.append(f"#attr_{key} = :val_{key}")
            expression_values[f":val_{key}"] = value
            expression_names[f"#attr_{key}"] = key

        update_expression = "SET " + ", ".join(update_parts)

        response = self.table.update_item(
            Key={
                "user_id": user_id,
                "request_id": request_id
            },
            UpdateExpression=update_expression,
            ExpressionAttributeValues=expression_values,
            ExpressionAttributeNames=expression_names,
            ReturnValues="ALL_NEW"
        )

        return response.get("Attributes")

from boto3.dynamodb.conditions import Key

from utils.aws_config import history_table


class HistoryService:
    def __init__(self):
        self.table = history_table

    def save_history(self, data: dict) -> None:
        self.table.put_item(Item=data)

    def get_history(self, user_id: str) -> list[dict]:
        items = []
        query_params = {
            "KeyConditionExpression": Key("user_id").eq(user_id)
        }

        while True:
            response = self.table.query(**query_params)
            items.extend(response.get("Items", []))

            last_key = response.get("LastEvaluatedKey")

            if not last_key:
                break

            query_params["ExclusiveStartKey"] = last_key

        return items

    def get_history_item(
        self,
        user_id: str,
        request_id: str
    ) -> dict | None:
        response = self.table.get_item(
            Key={
                "user_id": user_id,
                "request_id": request_id
            }
        )

        return response.get("Item")

    def update_history(
        self,
        user_id: str,
        request_id: str,
        data: dict
    ) -> None:
        if not data:
            raise ValueError("Update data cannot be empty")

        if "user_id" in data or "request_id" in data:
            raise ValueError("Primary key attributes cannot be updated")

        update_parts = []
        expression_names = {}
        expression_values = {}

        for index, (key, value) in enumerate(data.items()):
            name_placeholder = f"#k{index}"
            value_placeholder = f":v{index}"

            update_parts.append(
                f"{name_placeholder} = {value_placeholder}"
            )

            expression_names[name_placeholder] = key
            expression_values[value_placeholder] = value

        update_expression = "SET " + ", ".join(update_parts)

        self.table.update_item(
            Key={
                "user_id": user_id,
                "request_id": request_id
            },
            UpdateExpression=update_expression,
            ExpressionAttributeNames=expression_names,
            ExpressionAttributeValues=expression_values
        )
"""Checks that Python can talk to Claude."""
import anthropic
from dotenv import load_dotenv

load_dotenv()  # reads the API key from .env

client = anthropic.Anthropic()

message = client.messages.create(
    model="claude-haiku-5-5",
    max_tokens=300,
    messages=[{"role": "user", "content": "In one sentence, what is UPI?"}],
)

for block in message.content:
    if block.type == "text":
        print(block.text)

print("Tokens used:", message.usage.input_tokens, "in,", message.usage.output_tokens, "out")
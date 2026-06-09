from dotenv import load_dotenv
load_dotenv()

from groq import Groq
import os

print("API KEY FOUND:", os.environ.get("GROQ_API_KEY")[:10])

client = Groq(
    api_key=os.environ.get("GROQ_API_KEY")
)

response = client.chat.completions.create(
    model="llama-3.3-70b-versatile",
    messages=[
        {
            "role": "user",
            "content": "Say hello"
        }
    ]
)

print(response.choices[0].message.content)
print(response.choices[0].message.content)
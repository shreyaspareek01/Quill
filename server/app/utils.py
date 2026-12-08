from passlib.context import CryptContext
password_context = CryptContext(schemes=["bcrypt"],deprecated="auto")

def hash(password:str):
    return password_context.hash(password)

def verify(password:str,hashed_password:str):
    return password_context.verify(password,hashed_password)


class GroqResponseError(ValueError):
    """Raised when Groq returns HTTP 200 but the body is not usable text."""


def extract_groq_content(response_json: dict, feature: str) -> str:
    """Pull the assistant text out of a Groq chat completion.

    A Groq call can succeed at the HTTP level and still be useless: reasoning
    models such as gpt-oss spend the entire max_tokens budget on internal
    reasoning and return an empty `content`. Callers must see that as an error
    instead of propagating a blank string to the user.
    """
    try:
        content = response_json["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise GroqResponseError(
            f"Groq returned an unexpected response shape for {feature}"
        ) from exc

    if not content or not content.strip():
        raise GroqResponseError(
            f"Groq returned empty content for {feature}; the model may have "
            "spent the whole max_tokens budget on reasoning tokens"
        )

    return content.strip()
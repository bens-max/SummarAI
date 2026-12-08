import os
from dotenv import load_dotenv
from google import genai
from groq import Groq

load_dotenv()

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")
GEMINI_FALLBACK_MODEL = "gemini-3.6-flash"

GROQ_API_KEY = os.getenv("GROQ_API_KEY")

gemini_client = genai.Client(
    api_key=GEMINI_API_KEY
) if GEMINI_API_KEY else None

groq_client = Groq(
    api_key=GROQ_API_KEY
) if GROQ_API_KEY else None

MODELS = [
    ("Gemini", GEMINI_MODEL),
    ("Gemini", GEMINI_FALLBACK_MODEL),
    ("Groq","openai/gpt-oss-120b"),
    ("Groq","openai/gpt-oss-20b")
]

class EmptyModelResponseError(Exception):
    pass


def is_retryable_error(error):                                                          #Examines an error and decides whether another model should be attempted

    if isinstance(error, EmptyModelResponseError):
        return True
    
    retryable_status_codes = [408, 409, 429, 500, 502, 503, 504]                        #Recognize the error
    #408 - Request Timeout
    #409 - Conflict
    #429 - Too many requests
    #500 - Internal Server Error
    #502 - Bad Gateway
    #503 - Service Unavailable
    #504 - Gateway Timeout

    status_code = getattr(error, "status_code", None)                                   #getattr retrieves attribute name from an object

    if status_code is None:
        status_code = getattr(error, "code", None)

    try:                                                                                #Status code might be none or a string that cannot be converted into an interger so try and except is used
        if int(status_code) in retryable_status_codes:                                  #Converts the status code into an interger and checks whether that interger exists in out list
            return True

    #TypeError - Conversion cannot be performed on the given type
    #ValueError - The value cannot be converted into an interger
    except (TypeError, ValueError):
        pass

    #Checking gemini specific error
    if status_code in ("RESOURCE_EXHAUSTED", "UNAVAILABLE", "DEADLINE_EXCEEDED"):
        return True

    retryable_exception = {                                                             #Checking exception types
        "APIConnectionError",
        "APITimeoutError",
        "TimeoutError",
        "ConnectionError",
        "RateLimitError",
        "InternalServerError",
        "ServiceUnavailableError",
        "ServerError"
    }
    return type(error).__name__ in retryable_exception                                  #Checks the actual exceptions class name


def generate_response(prompt):                                                          #shifting between models

    last_error = None                                                                   #container that remembers the most recent value

    for provider, model in MODELS:                                                      #unpacking MODELS

        if provider == 'Gemini':                                                        #checks whether the current model is gemini
            if gemini_client is None:                                                   #if no api key then it is set to none
                print("Gemini API key missing. Skipping.")
                continue                                                                #moves to next item

        elif provider == 'Groq':                                                        #checks whether the current model is groq
            if groq_client is None:                                                     #if no api key then is is set to none
                print("Groq API key is missing. Skipping")
                continue                                                                #moves to next item

        print(f"Trying {provider}:{model}")

        try:

            if provider == 'Gemini':

                response = gemini_client.models.generate_content(                       #send request to gemini
                    model=model,
                    contents=prompt
                )

                result = response.text                                                  #storing generated content from ai

            elif provider == 'Groq':                                                    

                response = groq_client.chat.completions.create(                         #send request to groq
                    model=model,
                    messages=[
                        {
                            "role": "user",                                             #defines who is sending the message
                            "content": prompt                                           #contains the actual message/instructions
                        }
                    ],
                    temperature=0.3                                                     #controls models degree of randomness
                )

                result = response.choices[0].message.content                            #store the received response in result

            if not result or not result.strip():                                        #checks whether the model actually returned something
                raise EmptyModelResponseError("Model returned an empty response.")      #if the response is empty

            print(f"Successfully generated responce using {model}")

            return result

        except Exception as e:                                                          #handle the exception occured in try here

            print(f"{provider} model {model} failed: {e}")

            if not is_retryable_error(e):
                raise RuntimeError(
                    f"{provider} encountered a non-retryable error."
                ) from e                                                                #exception chaining

            last_error = e                                                              #if retryable then stored in last_error
            print("Trying the next available model...")

    raise RuntimeError(
        "All configured AI models failed. Please try again later."
    )from last_error
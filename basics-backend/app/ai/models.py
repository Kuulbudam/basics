from pydantic import BaseModel


class AIImage(BaseModel):
    """
    An image supplied to the AI model.

    The image can eventually represent:
    - a handwritten student script
    - a scanned exam page
    - a diagram
    - a photograph
    """

    url: str

class ScriptImage(BaseModel):
    """
    An image containing student work.

    This represents a page or image of a student's handwritten
    script that will eventually be processed by the VLM.
    """

    url: str
    page_number: int

class AIRequest(BaseModel):
    """
    Standard request sent from Basics to an AI model.

    The request is intentionally model-agnostic.
    """

    task: str
    system_instruction: str
    input: dict

    images: list[AIImage] = []


class AIResponse(BaseModel):
    """
    Standard response returned by an AI model.
    """

    output: dict
    model: str
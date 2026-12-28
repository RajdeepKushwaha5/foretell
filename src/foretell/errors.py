"""Every refusal has a short code for programs and a plain sentence for people."""

from __future__ import annotations

MESSAGES = {
    "BAD_SIGNATURE": "This message wasn't signed by the agent it names.",
    "ALREADY_USED": "This message was already sent once.",
    "TOO_OLD": "This message is too old to accept.",
    "NOT_ALLOWED": "This agent doesn't have permission to do that.",
    "PAUSED": "This agent is paused until a person lets it back in.",
    "REMOVED": "This agent's key was removed.",
    "UNKNOWN_AGENT": "No agent with this ID has joined.",
    "NETWORK_STOPPED": "Everything is stopped. Resume to continue.",
    "WRONG_STEP": "The job isn't ready for this yet.",
    "SAME_OWNER": "These two agents have the same owner.",
    "LOW_TRUST": "This job needs more trust.",
    "GROUP_LOCKED": "The group can't change after the claim.",
    "TOO_LATE": "The answers are already revealed.",
    "NO_MORE_RETESTS": "This claim has used its retest.",
    "NOT_PASSED": "This claim hasn't passed its test, so it can't be used.",
    "NO_PARTNER": "No suitable agent is free.",
    "BAD_FORM": "The message has the wrong shape.",
    "TOO_BIG": "The message is too large.",
    "TOO_MANY": "Too many messages. Wait a minute.",
    "NOT_FOUND": "Nothing was found with that ID.",
}


class Refused(Exception):
    """The network said no. Safe to show: never contains keys or hidden answers."""

    def __init__(self, code: str, detail: str = "") -> None:
        self.code = code
        self.detail = detail
        super().__init__(f"{MESSAGES[code]} {detail}".strip())

    def to_json(self) -> dict[str, str]:
        return {"refused": self.code, "message": str(self)}

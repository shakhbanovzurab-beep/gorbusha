"""What Leo's file writes take and return: each names one target of the person's own files."""

from enum import StrEnum
from typing import Self
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

from gorbusha.features.files.application.file_content import CONTENT_MAX
from gorbusha.features.files.channels.agent_read_models import Strict


class LeoTarget(StrEnum):
    """What Leo's switch is set on."""

    FILE = "file"
    FOLDER = "folder"


class SetLeoUse(Strict):
    """Arguments of Leo's switch: a file of the user's or a folder of theirs, never both."""

    file_id: UUID | None = Field(default=None, description="The user's file to switch.")
    folder_id: UUID | None = Field(
        default=None, description="The user's folder to switch: Leo then uses every file in it."
    )
    use: bool = Field(description="True to let Leo use it as knowledge, false to stop.")

    @model_validator(mode="after")
    def one_target(self) -> Self:
        """Exactly one of the file and the folder."""
        if (self.file_id is None) == (self.folder_id is None):
            message = "give either file_id or folder_id"
            raise ValueError(message)
        return self


class LeoUseSet(BaseModel):
    """Leo's switch after the change."""

    target: LeoTarget = Field(description="Whether a file or a folder was switched.")
    target_id: UUID = Field(description="The id of the file or folder.")
    use: bool = Field(description="Whether Leo uses it now.")


class MoveFile(Strict):
    """Arguments of a move."""

    file_id: UUID = Field(description="The user's file to move.")
    folder_id: UUID | None = Field(description="The user's folder to move it into; null: root.")


class FileMoved(BaseModel):
    """Where the file is now."""

    file_id: UUID = Field(description="The moved file.")
    folder_id: UUID | None = Field(description="Its folder now; null at the root.")


class RenameFile(Strict):
    """Arguments of a rename."""

    file_id: UUID = Field(description="The user's file to rename.")
    name: str = Field(min_length=1, max_length=255, description="Its new name.")


class FileRenamed(BaseModel):
    """The file's new name."""

    file_id: UUID = Field(description="The renamed file.")
    name: str = Field(description="Its name now.")


class DeleteFile(Strict):
    """Arguments of a deletion."""

    file_id: UUID = Field(description="The user's file to delete.")


class DeletedFile(BaseModel):
    """The deleted file."""

    file_id: UUID = Field(description="The file that is gone from the user's files.")


class WriteText(Strict):
    """Arguments of writing a text file: a new one by name, or an existing one by id."""

    file_id: UUID | None = Field(
        default=None,
        description="The user's plain-text file to replace. Omit it to create a new file.",
    )
    name: str | None = Field(
        default=None,
        min_length=1,
        max_length=120,
        description=(
            "A new file's name, with .txt, .md, .csv or .json at the end. Omit it when "
            "file_id is given."
        ),
    )
    content: str = Field(
        max_length=CONTENT_MAX, description="The text to write, exactly as the user wants it."
    )
    folder_id: UUID | None = Field(
        default=None,
        description="For a new file, the user's folder; null: My files. Not with file_id.",
    )

    @model_validator(mode="after")
    def one_target(self) -> Self:
        """Either an existing file by id or a new one by name, never both."""
        if (self.file_id is None) == (self.name is None):
            message = "give either file_id or name"
            raise ValueError(message)
        if self.file_id is not None and self.folder_id is not None:
            message = "folder_id applies to a new file only"
            raise ValueError(message)
        return self


class TextFile(BaseModel):
    """A new or changed text file."""

    file_id: UUID = Field(description="The file's id, for files.read and files.write.")
    name: str = Field(description="Its name.")
    size_bytes: int = Field(description="Its size in bytes.")
    folder_id: UUID | None = Field(description="Its folder; null at the root.")
    created: bool = Field(description="True for a new file; false when its text was replaced.")

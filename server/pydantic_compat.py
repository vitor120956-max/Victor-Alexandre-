"""Pydantic 2 API subset with a Pydantic 1 fallback for embedded Android.

The desktop keeps the declared Pydantic 2 dependency. The Android runtime uses
Pydantic 1 (pure Python; no Rust pydantic-core wheel), which FastAPI supports.
This adapter is intentionally limited to the API surface used in this repo.
"""
from __future__ import annotations

import re

import pydantic as _pydantic

_MAJOR = int(_pydantic.VERSION.split(".", 1)[0])

if _MAJOR >= 2:
    from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator
else:
    from typing import get_args, get_origin

    from pydantic.fields import FieldInfo as _FieldInfo
    from pydantic.fields import Undefined as _Undefined
    from pydantic.main import ModelMetaclass as _ModelMetaclass

    ConfigDict = dict
    ValidationError = _pydantic.ValidationError

    def Field(default: object = _Undefined, **kwargs: object) -> object:
        """Translate the Pydantic 2 field options used here to Pydantic 1."""
        minimum = kwargs.pop("min_length", None)
        maximum = kwargs.pop("max_length", None)
        if minimum is not None:
            kwargs["_jarvis_v2_min_length"] = minimum
        if maximum is not None:
            kwargs["_jarvis_v2_max_length"] = maximum
        pattern = kwargs.pop("pattern", None)
        if pattern is not None:
            kwargs["regex"] = pattern
        extra = kwargs.pop("json_schema_extra", None)
        if isinstance(extra, dict):
            # Pydantic 1 places extra Field keyword arguments directly into the
            # generated JSON Schema, matching the metadata expected by the UI.
            kwargs.update(extra)
        return _pydantic.Field(default, **kwargs)

    def _mapping_size_validator(low: int | None, high: int | None):
        def check_mapping_size(cls, value):
            if value is None:
                return value
            size = len(value)
            if low is not None and size < low:
                raise ValueError(f"must contain at least {low} item(s)")
            if high is not None and size > high:
                raise ValueError(f"must contain at most {high} item(s)")
            return value
        return check_mapping_size

    class _CompatModelMeta(_ModelMetaclass):
        @property
        def model_fields(cls):  # noqa: N805 - class property is Pydantic's v2 API
            return cls.__fields__

        def __new__(mcls, name: str, bases: tuple[type, ...], namespace: dict, **kwargs: object):
            config = namespace.pop("model_config", None)
            annotations = dict(namespace.get("__annotations__", {}))
            annotations.pop("model_config", None)
            namespace["__annotations__"] = annotations
            for field_name, field_info in list(namespace.items()):
                if not isinstance(field_info, _FieldInfo):
                    continue
                minimum = field_info.extra.pop("_jarvis_v2_min_length", None)
                maximum = field_info.extra.pop("_jarvis_v2_max_length", None)
                annotation = annotations.get(field_name)
                origin = get_origin(annotation)
                annotation_text = annotation if isinstance(annotation, str) else ""
                is_sequence = origin in (list, tuple, set, frozenset) or bool(
                    re.search(r"\b(?:list|List|tuple|Tuple|set|Set|frozenset)\s*\[", annotation_text)
                )
                is_mapping = origin is dict or bool(re.search(r"\b(?:dict|Dict)\s*\[", annotation_text))
                if is_sequence:
                    if minimum is not None:
                        field_info.min_items = minimum
                    if maximum is not None:
                        field_info.max_items = maximum
                elif is_mapping:
                    if minimum is not None or maximum is not None:
                        validator_name = f"_jarvis_length_{field_name}"
                        checker = _mapping_size_validator(minimum, maximum)
                        namespace[validator_name] = _pydantic.validator(field_name, allow_reuse=True)(checker)
                else:
                    if minimum is not None:
                        field_info.min_length = minimum
                    if maximum is not None:
                        field_info.max_length = maximum
            if isinstance(config, dict):
                values: dict[str, object] = {}
                if "extra" in config:
                    values["extra"] = config["extra"]
                if "populate_by_name" in config:
                    values["allow_population_by_field_name"] = config["populate_by_name"]
                if "str_strip_whitespace" in config:
                    values["anystr_strip_whitespace"] = config["str_strip_whitespace"]
                if "validate_assignment" in config:
                    values["validate_assignment"] = config["validate_assignment"]
                parent_config = namespace.get("Config", getattr(bases[0], "Config", object) if bases else object)
                namespace["Config"] = type("Config", (parent_config,), values)
            return super().__new__(mcls, name, bases, namespace, **kwargs)

    class BaseModel(_pydantic.BaseModel, metaclass=_CompatModelMeta):
        def model_dump(self, **kwargs: object) -> dict[str, object]:
            kwargs.pop("mode", None)
            return self.dict(**kwargs)

        @classmethod
        def model_validate(cls, value: object, **kwargs: object):
            kwargs.pop("strict", None)
            kwargs.pop("from_attributes", None)
            return cls.parse_obj(value)

        @classmethod
        def model_json_schema(cls, **kwargs: object) -> dict[str, object]:
            kwargs.pop("mode", None)
            return cls.schema(**kwargs)

    def field_validator(*fields: str, mode: str = "after", **kwargs: object):
        """Adapt the small Pydantic 2 field-validator subset used in this code."""
        def decorate(function):
            if isinstance(function, classmethod):
                function = function.__func__
            kwargs.pop("check_fields", None)
            return _pydantic.validator(
                *fields,
                pre=mode == "before",
                allow_reuse=True,
                **kwargs,
            )(function)
        return decorate

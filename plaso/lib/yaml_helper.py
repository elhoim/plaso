"""Helper to read YAML definitions."""

import yaml


class YAMLHelper:
    """YAML helper."""

    # The libyaml based loader is considerably faster, but not available on every
    # platform.
    _FAST_LOADER = getattr(yaml, "CSafeLoader", None)

    @classmethod
    def ReadDocuments(cls, file_object):
        """Reads the documents of a YAML file.

        Args:
          file_object (file): YAML file-like object, which must be seekable.

        Returns:
          iterable[object]: documents.

        Raises:
          yaml.YAMLError: if the YAML file cannot be read.
        """
        if cls._FAST_LOADER is not None:
            file_offset = file_object.tell()
            try:
                return list(yaml.load_all(file_object, Loader=cls._FAST_LOADER))

            except yaml.YAMLError:
                # libyaml is more strict than the Python based loader.
                file_object.seek(file_offset)

        return yaml.safe_load_all(file_object)

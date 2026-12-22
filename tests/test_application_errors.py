import logging
import unittest

from b3_selic_pre.application.errors import (
    CommunicationError,
    PersistenceBusyError,
    PersistenceCorruptionError,
    PersistenceError,
    PersistenceMigrationError,
)
from b3_selic_pre.presentation.logging_utils import (
    communication_exit_code,
    is_communication_error,
    is_persistence_error,
    persistence_exit_code,
)


class CommunicationErrorTest(unittest.TestCase):
    def test_is_exception_with_message(self):
        error = CommunicationError("falha de rede")
        self.assertIsInstance(error, Exception)
        self.assertEqual(str(error), "falha de rede")

    def test_can_be_raised_and_caught(self):
        with self.assertRaises(CommunicationError):
            raise CommunicationError("falha")


class PersistenceErrorTest(unittest.TestCase):
    def test_is_not_a_communication_error(self):
        error = PersistenceError("banco indisponível")
        self.assertIsInstance(error, Exception)
        self.assertNotIsInstance(error, CommunicationError)
        self.assertFalse(is_communication_error(error))
        self.assertTrue(is_persistence_error(error))

    def test_operational_subclasses(self):
        for error_type in (
            PersistenceBusyError,
            PersistenceCorruptionError,
            PersistenceMigrationError,
        ):
            with self.subTest(error_type=error_type):
                error = error_type("operação")
                self.assertIsInstance(error, PersistenceError)
                self.assertNotIsInstance(error, CommunicationError)

    def test_cli_classifies_persistence_separately(self):
        logger = logging.getLogger("test.persistence")
        error = PersistenceError("disco cheio")
        self.assertIsNone(communication_exit_code(logger, error))
        self.assertEqual(persistence_exit_code(logger, error), 1)
        comm = CommunicationError("rede")
        self.assertEqual(communication_exit_code(logger, comm), 1)
        self.assertIsNone(persistence_exit_code(logger, comm))


if __name__ == "__main__":
    unittest.main()

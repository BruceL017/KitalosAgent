import pytest
import os
from src.core.secret_manager import SecretManager


@pytest.mark.asyncio
async def test_secret_manager_encrypt_decrypt():
    os.environ["ENCRYPTION_KEY"] = "test-key-for-unit-tests-only-32bytes"
    sm = SecretManager()
    plaintext = "sk-test-key-only-for-unit-tests"
    encrypted = sm.encrypt(plaintext)
    assert encrypted != plaintext
    assert encrypted.startswith("enc:")
    decrypted = sm.decrypt(encrypted)
    assert decrypted == plaintext


@pytest.mark.asyncio
async def test_secret_manager_no_double_encrypt():
    os.environ["ENCRYPTION_KEY"] = "test-key-for-unit-tests-only-32bytes"
    sm = SecretManager()
    plaintext = "sk-test-key-only-for-unit-tests"
    encrypted = sm.encrypt(plaintext)
    encrypted2 = sm.encrypt(encrypted)
    assert encrypted2 == encrypted


@pytest.mark.asyncio
async def test_secret_manager_mock_key_passthrough():
    os.environ["ENCRYPTION_KEY"] = "test-key-for-unit-tests-only-32bytes"
    sm = SecretManager()
    # Mock keys should still be encryptable but decryptable
    mock_key = "sk-mock-key"
    encrypted = sm.encrypt(mock_key)
    decrypted = sm.decrypt(encrypted)
    assert decrypted == mock_key


@pytest.mark.asyncio
async def test_secret_manager_disabled_without_key():
    os.environ.pop("ENCRYPTION_KEY", None)
    sm = SecretManager()
    assert not sm.enabled
    assert sm.encrypt("hello") == "hello"
    assert sm.decrypt("hello") == "hello"

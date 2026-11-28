import pytest
from aquaroster.workflow import Session

@pytest.fixture(scope='session')
def session():
    return Session()

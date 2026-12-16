import os

from app.services import fake_data, real_data


USE_FAKE = os.getenv("USE_FAKE_DATA", "0") == "1"
data_service = fake_data if USE_FAKE else real_data

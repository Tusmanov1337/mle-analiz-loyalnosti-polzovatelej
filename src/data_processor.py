import pandas as pd
from .database import get_sql_data
from pathlib import Path
import phik

class DataProcessor:
    currency_path = 'data/final_tickets_tenge_df.csv'

    def __init__(self):
        self.data = None
        self.currency_rates = None
        self.user_profile = None

    def load_data(self):
        self.data = get_sql_data()
        if isinstance(self.data, pd.DataFrame):
            print('load_data - Успешно создан DataFrame данных об активности пользователей')
        return self.data

    def load_currency_rates(self, file_path=currency_path):
        self.currency_rates = pd.read_csv(file_path)
        if isinstance(self.currency_rates, pd.DataFrame):
            print('load_currency_rates - Успешно загружен DataFrame с курсом валюты')
        return self.currency_rates
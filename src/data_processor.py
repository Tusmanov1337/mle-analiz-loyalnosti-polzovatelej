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

    def preprocess_data(self, filter_revenue=True, remove_duplicates=True):
        if self.data is None or self.currency_rates is None:
            raise RuntimeError('Сначала загрузите оба файла.')

        df = self.data.copy()
        rates = self.currency_rates.copy()
        rates['data'] = pd.to_datetime(rates['data']).dt.normalize()
        df['created_dt_msk'] = pd.to_datetime(
            df['created_dt_msk']).dt.normalize()
        df['created_ts_msk'] = pd.to_datetime(df['created_ts_msk'])

        df[['created_dt_msk', 'currency_code', 'revenue']] = (
            df[['created_dt_msk', 'currency_code', 'revenue']].apply(lambda row: self.converter(row, rates), axis=1))

        if not df['currency_code'].eq('rub').all():
            raise ValueError(
                'После конвертации остались валюты, отличные от RUB.')

        df = df.rename(columns={'revenue': 'revenue_rub'})
        df = df.drop(columns='currency_code')
        print('preprocess_data - валюта в данных приведена к рублям ')

        for column in ['order_id', 'event_id']:
            df[column] = df[column].astype('object')

        print('preprocess_data - типы данных столбцов order_id и event_id приведены к object ')

        df['tickets_count'] = pd.to_numeric(
            df['tickets_count'], errors='raise').astype('int8')
        df['days_since_prev'] = pd.to_numeric(
            df['days_since_prev'], errors='coerce')
        print(
            'preprocess_data - столбцы tickets_count и days_since_prev приведены к int-8 ')
        for column in ['service_name', 'region_name', 'city_name']:
            df[column] = (
                df[column].astype('string').str.casefold().str.strip()
                .str.replace(r'\s+', '_', regex=True)
                .str.replace(r'_+', '_', regex=True)
            )

        print('preprocess_data - проведена нормализация столбцов service_name, region_name, city_name')

        if filter_revenue:
            q99 = df['revenue_rub'].quantile(0.99)
            df = df.loc[df['revenue_rub'].gt(
                0) & df['revenue_rub'].le(q99)].copy()
            print('preprocess_data -  фильтрация выбросов в столбце revenue_rub ')


        if remove_duplicates:
            content_columns = ['user_id', 'created_ts_msk', 'device_type_canonical',
                               'service_name', 'event_id', 'revenue_rub',]
            df = df.drop_duplicates(subset=content_columns, keep='first')
            print('preprocess_data - удалены дубликаты заказов пользователей')
        self.data = df.reset_index(drop=True)

        print('preprocess_data -  ****** Предобработка данных завершена ********')

        return self.data

    def create_user_profile(self, filter_order_count = True):
        if self.data is None:
            raise RuntimeError(
                'Сначала вызовите load_data() и preprocess_data().')

        self.user_profile = (
            self.data.sort_values('created_ts_msk').groupby('user_id').agg(
                first_order_date=('created_ts_msk', 'min'),
                last_order_date=('created_ts_msk', 'max'),
                first_device=('device_type_canonical', 'first'),
                first_region=('region_name', 'first'),
                first_genre=('event_type_main', 'first'),
                orders_count=('order_id', 'nunique'),
                avg_revenue=('revenue_rub', 'mean'),
                avg_days_between_orders=('days_since_prev', 'mean'),
            ).reset_index())
        print('create_user_profile - собран профиль пользователя')

        self.user_profile['is_two'] = (
            self.user_profile['orders_count'].ge(2).astype('int8'))

        print('create_user_profile -  добавлен признак более двух заказов')
        if filter_order_count:
            self.user_profile = self.user_profile.loc[self.user_profile['orders_count'] < 9987].copy()
            self.user_profile = self.user_profile.loc[
                (self.user_profile['orders_count'] <= self.user_profile['orders_count'].quantile(0.99))].copy()
            print('create_user_profile - очищены выбросы в профилях пользователей')
        return self.user_profile


    def calculate_retention(self):
        segments = ['first_device', 'first_region', 'first_genre']
        retention_results = {}
        for segment in segments:
            retention_results[segment] = self.calculate_retention_per_segment(self.user_profile, segment)

        self.retention_results = retention_results
        self.retention_results['first_region'] = self.retention_results['first_region'].nlargest(10, 'users_count')
        print('calculate_retention - создан словарь с результатами расчета удержания')

    def check_sport_hypothes(self, comparisons=None, activity_segment=None, top_n=10):
        hypothes = 'Гипотеза 1 - клиенты спортивных мерояприятий возвращаются чаще, чем посетители концертов'
        genre_df = self.retention_results['first_genre']
        concert_retention = genre_df.loc[genre_df['first_genre']
                                         == 'концерты', 'repeat_pct'].item()
        sport_retention = genre_df.loc[genre_df['first_genre']
                                       == 'спорт', 'repeat_pct'].item()
        if sport_retention > concert_retention:
            self.hypothis_1_result = hypothes + \
                                     f' правдива: поситители спортивных мероприятий чаще совершают повторный заказ {sport_retention} против {concert_retention}'
        else:
            self.hypothis_1_result = hypothes + \
                                     f' не подверждается: поситители концертов чаще совершают повторный заказ {concert_retention} против {sport_retention}'
        print('check_sport_hypothes - Гипотеза про спортивные мероприятия обработана')
        return self.hypothis_1_result

    def check_region_hypothes(self):
        hypothes = 'Гипотеза 2 — в регионах, где больше всего пользователей посещают мероприятия, выше доля повторных заказов'
        region_df = self.retention_results['first_region'].sort_values('repeat_pct', ascending=False)
        top_users_regions = set(region_df.nlargest(3, 'users_count')['first_region'])
        top_repeat_regions = region_df.head(3)['first_region'].tolist()
        if top_users_regions == set(top_repeat_regions):
            self.hypothis_2_result = 'Гипотеза 2 — в регионах, где больше всего пользователей посещают мероприятия, выше доля повторных заказов' + ' подтверждается'
        else:
            regions = ', '.join(top_repeat_regions)
            self.hypothis_2_result = 'Гипотеза 2 — в регионах, где больше всего пользователей посещают мероприятия, выше доля повторных заказов' + ' не подверждается'
        print('check_region_hypothes - Гипотеза про регионы обработана')
        return self.hypothis_2_result

    def calculate_segment_correlations(self, target='orders_count'):
        df = self.user_profile.copy()
        date_cols = ['first_order_date', 'last_order_date']
        for col in date_cols:
            df[col] = (df[col] - df[col].min()).dt.days
        features = [   
            'first_order_date',
            'last_order_date',
            'first_device',
            'first_region',
            'first_genre',
            'avg_revenue',
            'avg_days_between_orders',
            target
            ]

        interval_cols = [
            'first_order_date',
            'last_order_date',
            'avg_revenue',
            'avg_days_between_orders',
            target
        ]

        self.corr_matrix = df[features].phik_matrix(interval_cols=interval_cols)
        self.orders_corr = (self.corr_matrix[[target]].drop(index=target).sort_values(target, ascending=False))

        print('calculate_segment_correlations - расчитана матрица корелляции')
        segments = {
        '1 заказ': df[target] == 1,
        '2 заказа': df[target] == 2,
        '3-4 заказа': df[target].between(3, 4),
        '5 и более заказов': df[target] >= 5
        }

        segment_features = [col for col in features if col != target]
        segment_interval_cols = [col for col in interval_cols if col != target]

        self.segment_corr = {}

        for segment_name, seg_mask in segments.items():
            seg_df = df.copy()
            seg_df['segment'] = seg_mask.loc[seg_df.index].astype(int)
            corr = seg_df[['segment'] + segment_features].phik_matrix(interval_cols=segment_interval_cols)
            self.segment_corr[segment_name] = (corr[['segment']].drop(index='segment').sort_values('segment', ascending=False))

        print('calculate_segment_correlations - рассчитаны корреляции для сегментов')

    def get_report(self):
        print('\n')
        print('ОТЧЁТ ПО АНАЛИЗУ')
        print('=' * 60)
        print('\n1. Максимальное удержание по сегментам наблюдается:')
        for segment, df in self.retention_results.items():
            max_row = df.loc[df['repeat_pct'].idxmax()]
            print(f'{segment}: {max_row[segment]} — {max_row["repeat_pct"]:.2f}%')
        print('\n2. Проверка гипотезы 1:')
        print(self.hypothis_1_result)
        print('\n3. Проверка гипотезы 2:')
        print(self.hypothis_2_result)
        print('\n4. Максимальная корреляция с количеством заказов наблюдается с:')
        max_corr = self.orders_corr.iloc[0]
        print(f'{max_corr.name}: {max_corr.iloc[0]:.2f}')

        print('\n5. Топ-3 признака по корреляции для каждого сегмента, разбитых по количеству заказов пользователей:')
        for segment, corr_df in self.segment_corr.items():
            print(f'\n{segment}:')
            top_features = corr_df.head(3)
            for feature, row in top_features.iterrows():
                print(f'  {feature}: {row.iloc[0]:.4f}')
        print('\n' + '=' * 60)

    @staticmethod
    def converter(row, rates):
        if row['currency_code'] != 'kzt':
            return row

        kurs_row = rates.loc[rates['data'] == row['created_dt_msk']]
        kurs_row = kurs_row.iloc[0]
        row['revenue'] = (
                row['revenue'] * kurs_row['curs'] / kurs_row['nominal'])
        row['currency_code'] = 'rub'

        return row

    @staticmethod
    def calculate_retention_per_segment(df, segment):
        stats = (df.groupby(segment, dropna=False).agg(
            users_count=('user_id', 'nunique'),
            one_order_users=('is_two', lambda x: (x == 0).sum()),
            repeat_users=('is_two', lambda x: (x == 1).sum())).reset_index())
        stats['one_order_pct'] = (
                stats['one_order_users'] / stats['users_count'] * 100).round(2)
        stats['repeat_pct'] = (stats['repeat_users'] /
                               stats['users_count'] * 100).round(2)
        stats.insert(0, 'segment', segment)
        return stats
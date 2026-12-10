from src.data_processor import DataProcessor


def main():
    afisha_data = DataProcessor()
    afisha_data.load_data()
    afisha_data.load_currency_rates()
    afisha_data.preprocess_data()
    afisha_data.create_user_profile()
    afisha_data.calculate_retention()
    afisha_data.check_region_hypothes()
    afisha_data.check_sport_hypothes()
    afisha_data.calculate_segment_correlations()
    afisha_data.get_report()

if __name__ == '__main__':
    main()
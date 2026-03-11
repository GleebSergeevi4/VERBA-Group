import pandas as pd
import numpy as np
from datetime import datetime
import glob
from loguru import logger


def find_latest_catalog():
    files = glob.glob("wildberries_catalog_*.xlsx")
    
    if not files:
        print("Не найдены файлы каталога")
        return None
    
    latest_file = max(files)
    print(f"Найден каталог: {latest_file}")
    return latest_file


def filter_products(input_file, min_rating=4.5, max_price=10000):
    print(f"Загружаем каталог...")
    df = pd.read_excel(input_file, engine='openpyxl')
    
    print(f"Всего товаров: {len(df)}")
    
    # Чистим данные
    df = df.copy()
    df['Рейтинг'] = pd.to_numeric(df['Рейтинг'], errors='coerce').fillna(0)
    df['Цена'] = pd.to_numeric(df['Цена'], errors='coerce').fillna(0)
    df['Характеристики'] = df['Характеристики'].fillna('')
    df['Название селлера'] = df['Название селлера'].fillna('')
    
    # Фильтруем
    good_rating = df['Рейтинг'] >= min_rating
    good_price = (df['Цена'] > 0) & (df['Цена'] <= max_price)
    
    print(f"С рейтингом >= {min_rating}: {good_rating.sum()}")
    print(f"С ценой <= {max_price}: {good_price.sum()}")
    
    result = df[good_rating & good_price].copy()
    result = result.sort_values(['Рейтинг', 'Количество отзывов'], ascending=[False, False])
    
    print(f"Подходящих товаров: {len(result)}")
    return result


def save_results(df):
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"выборка_товаров_{timestamp}.xlsx"
    
    # Статистика
    stats = [
        'Отобрано по критериям:',
        '   Рейтинг от 4.5',
        '   Цена до 10 000 руб',
        '',
        f'Найдено: {len(df)} товаров',
        f'Средний рейтинг: {df["Рейтинг"].mean():.1f}',
        f'Средняя цена: {df["Цена"].mean():.0f} руб'
    ]
    
    with pd.ExcelWriter(filename, engine='openpyxl') as writer:
        pd.DataFrame({'Статистика': stats}).to_excel(writer, sheet_name='Инфо', index=False)
        df.to_excel(writer, sheet_name='Товары', index=False)
    
    print(f"Сохранено: {filename}")
    return filename


def show_stats(df):
    if len(df) == 0:
        print("Нечего анализировать")
        return
    
    print("\n--- СТАТИСТИКА ---")
    print(f"Цены: {df['Цена'].min():.0f} - {df['Цена'].max():.0f} руб (среднее {df['Цена'].mean():.0f})")
    print(f"Рейтинги: {df['Рейтинг'].min():.1f} - {df['Рейтинг'].max():.1f} (среднее {df['Рейтинг'].mean():.2f})")
    
    print("\nЛучшие товары:")
    top = df.head(5)[['Название', 'Цена', 'Рейтинг', 'Количество отзывов']]
    
    for _, row in top.iterrows():
        name = row['Название'][:40] + "..." if len(row['Название']) > 40 else row['Название']
        print(f"  {row['Рейтинг']:.1f} {row['Цена']:.0f}₽ ({row['Количество отзывов']} отз.) - {name}")


if __name__ == "__main__":
    catalog_file = find_latest_catalog()
    if not catalog_file:
        exit()
    
    filtered = filter_products(catalog_file)
    
    if len(filtered) > 0:
        show_stats(filtered)
        output = save_results(filtered)
        print(f"\nГотово! Файл: {output}")
    else:
        print("Ничего не найдено")

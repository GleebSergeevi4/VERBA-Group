import requests
import pandas as pd
from datetime import datetime
from typing import Dict, List, Optional
from loguru import logger

from get_token import get_token


HEADERS = {
    'accept': '*/*',
    'accept-language': 'ru-RU,ru;q=0.9',
    'priority': 'u=1, i',
    'referer': 'https://www.wildberries.ru/catalog/0/search.aspx?search=%D0%BF%D0%B0%D0%BB%D1%8C%D1%82%D0%BE%20%D0%B8%D0%B7%20%D0%BD%D0%B0%D1%82%D1%83%D1%80%D0%B0%D0%BB%D1%8C%D0%BD%D0%BE%D0%B9%20%D1%88%D0%B5%D1%80%D1%81%D1%82%D0%B8',
    'sec-ch-ua': '"Chromium";v="142", "Google Chrome";v="142", "Not_A Brand";v="99"',
    'sec-ch-ua-mobile': '?0',
    'sec-ch-ua-platform': '"Windows"',
    'sec-fetch-dest': 'empty',
    'sec-fetch-mode': 'cors',
    'sec-fetch-site': 'same-origin',
    'user-agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36',
    'x-requested-with': 'XMLHttpRequest',
    'x-spa-version': '13.15.1',
    'x-userid': '0',
}


class WbCatalogParser:
    SEARCH_URL = "https://www.wildberries.ru/__internal/u-search/exactmatch/sng/common/v18/search"

    DEFAULT_PARAMS = {
        "ab_testing": ["false", "false"],
        "appType": "1",
        "curr": "rub",
        "dest": "-1257786",
        "hide_dtype": "11",
        "inheritFilters": "false",
        "lang": "ru",
        "page": "1",
        "resultset": "catalog",
        "sort": "popular",
        "spp": "30",
        "suppressSpellcheck": "false",
        "query": "пальто из натуральной шерсти",
    }

    def __init__(self, query: str = "пальто из натуральной шерсти"):
        self.query = query
        self.token: Optional[str] = None
        self.working_cdn_domain = None
        self._update_token()

    def _update_token(self):
        self.token = get_token()
        logger.info(f"Токен {'получен' if self.token else 'не получен'}")

    def get_fetch(self, query: str, page: int = 1, retries: int = 2) -> Optional[Dict]:
        params = self.DEFAULT_PARAMS.copy()
        params["query"] = query
        params["page"] = str(page)

        for attempt in range(1, retries + 2):
            cookies = {"x_wbaas_token": self.token} if self.token else {}
            
            response = requests.get(
                self.SEARCH_URL,
                params=params,
                cookies=cookies,
                headers=HEADERS
            )
            
            if response.status_code == 498:
                logger.warning("Токен устарел, обновляем")
                self._update_token()
                continue
                
            if response.status_code != 200:
                logger.warning(f"Ошибка запроса: {response.status_code}")
                return None

            try:
                json_data = response.json()
                
                if json_data and 'products' in json_data:
                    products_count = len(json_data.get('products', []))
                    logger.info(f"Найдено товаров: {products_count}")
                elif json_data and 'data' in json_data:
                    data_section = json_data.get('data', {})
                    if 'products' in data_section:
                        products_count = len(data_section.get('products', []))
                        logger.info(f"Найдено товаров: {products_count}")
                        
                return json_data
            except Exception as e:
                logger.error(f"Ошибка обработки ответа: {e}")
                return None

        logger.warning("Не удалось получить данные")
        return None

    def parse_product_data(self, product: Dict) -> Dict:
        """Парсинг данных товара"""
        product_id = product.get("id", "")
        
        # Цена из размеров
        price = 0
        sizes_list = []
        if product.get("sizes"):
            prices = [size.get("price", {}).get("product", 0) for size in product["sizes"]]
            price = min(price for price in prices if price > 0) / 100 if prices else 0
            sizes_list = [size.get("name", "") for size in product["sizes"] if size.get("name")]
        
        # Название бренда
        seller_name = product.get("brand", "").strip()
        if not seller_name:
            seller_name = product.get("supplier", "")
        
        # Базовая информация
        data = {
            "Ссылка на товар": f"https://www.wildberries.ru/catalog/{product_id}/detail.aspx",
            "Артикул": str(product_id),
            "Название": product.get("name", ""),
            "Цена": price,
            "Описание": "",
            "Ссылки на изображения": "",
            "Характеристики": "",
            "Название селлера": seller_name,
            "Ссылка на селлера": "",
            "Размеры товара": ", ".join(sizes_list),
            "Остатки по товару": product.get("totalQuantity", 0),
            "Рейтинг": product.get("reviewRating", 0),
            "Количество отзывов": product.get("feedbacks", 0)
        }
        
        # Рабочие изображения с оптимизированной проверкой CDN
        pics = product.get("pics")
        if pics and isinstance(pics, int) and pics > 0:
            product_id_str = str(product_id)
            
            if len(product_id_str) >= 6:
                vol = product_id_str[:4]
                part = product_id_str[:6]
            else:
                vol = "0000"
                part = "000000"
            
            working_domain = None
            
            # Сначала проверяем сохранённый CDN
            if self.working_cdn_domain:
                if "geobasket" in self.working_cdn_domain:
                    test_url = f"https://{self.working_cdn_domain}/vol{vol}/part{part}/{product_id}/images/big/1.webp"
                else:
                    test_url = f"https://{self.working_cdn_domain}/vol{vol}/part{part}/{product_id}/images/big/1.jpg"
                
                try:
                    response = requests.head(test_url, timeout=3)
                    if response.status_code == 200:
                        working_domain = self.working_cdn_domain
                except Exception:
                    self.working_cdn_domain = None
            
            # Если сохранённый не работает, ищем новый
            if not working_domain:
                # Пробуем альтернативные (самые рабочие первыми)
                alt_domains = [
                    "spb-basket-cdn-01bl.geobasket.ru",
                    "spb-basket-cdn-02bl.geobasket.ru", 
                    f"basket-{vol.zfill(2)}.wbstatic.net"
                ]
                
                for domain in alt_domains:
                    if "geobasket" in domain:
                        test_url = f"https://{domain}/vol{vol}/part{part}/{product_id}/images/big/1.webp" 
                    else:
                        test_url = f"https://{domain}/vol{vol}/part{part}/{product_id}/images/big/1.jpg"
                    
                    try:
                        response = requests.head(test_url, timeout=3)
                        if response.status_code == 200:
                            working_domain = domain
                            self.working_cdn_domain = domain  # Сохраняем для следующих товаров
                            logger.info(f"Найден CDN: {working_domain}")
                            break
                    except Exception:
                        continue
                
                # Если альтернативные не работают, пробуем стандартные
                if not working_domain:
                    cdn_prefixes = ["01", "02", "03", "04", "05"]
                    for prefix in cdn_prefixes:
                        test_domain = f"basket-{prefix}.wb.ru"
                        test_url = f"https://{test_domain}/vol{vol}/part{part}/{product_id}/images/big/1.jpg"
                        
                        try:
                            response = requests.head(test_url, timeout=3)
                            if response.status_code == 200:
                                working_domain = test_domain
                                self.working_cdn_domain = test_domain
                                logger.info(f"Найден CDN: {working_domain}")
                                break
                        except Exception:
                            continue
            
            # Формируем ссылки
            image_urls = []
            if working_domain:
                for i in range(1, min(pics + 1, 4)):
                    if "geobasket" in working_domain:
                        image_url = f"https://{working_domain}/vol{vol}/part{part}/{product_id}/images/big/{i}.webp"
                    else:
                        image_url = f"https://{working_domain}/vol{vol}/part{part}/{product_id}/images/big/{i}.jpg"
                    image_urls.append(image_url)
                
                data["Ссылки на изображения"] = ", ".join(image_urls)
                data["CDN домен"] = working_domain
            else:
                data["Ссылки на изображения"] = "CDN недоступен"
                logger.warning(f"CDN не найден для товара {product_id}")
        
        # Характеристики
        characteristics = []
        if product.get("colors"):
            colors = [color.get("name", "") for color in product["colors"] if color.get("name")]
            if colors:
                characteristics.append(f"Цвет: {', '.join(colors)}")
        
        if product.get("entity"):
            characteristics.append(f"Тип: {product['entity']}")
        
        if product.get("supplier"):
            characteristics.append(f"Производитель: {product['supplier']}")
            
        data["Характеристики"] = "; ".join(characteristics) if characteristics else ""
        
        # Описание
        description_parts = []
        if product.get("name"):
            description_parts.append(product["name"])
        if product.get("entity") and product["entity"] not in product.get("name", "").lower():
            description_parts.append(f"({product['entity']})")
        
        data["Описание"] = " ".join(description_parts) if description_parts else ""
        
        # Ссылка на продавца
        supplier_id = product.get("supplierId")
        if supplier_id:
            data["Ссылка на селлера"] = f"https://www.wildberries.ru/seller/{supplier_id}"
        
        return data

    def parse_catalog(self, max_pages: int = 5, max_products: int | None = None) -> List[Dict]:
        """Парсинг каталога товаров"""
        all_products = []
        
        for page in range(1, max_pages + 1):
            logger.info(f"Парсим страницу {page}")
            
            data = self.get_fetch(query=self.query, page=page)
            if not data:
                logger.warning(f"Не удалось получить данные для страницы {page}")
                break
                
            products = data.get("products", [])
            if not products and "data" in data:
                products = data.get("data", {}).get("products", [])
                
            if not products:
                logger.info(f"Нет товаров на странице {page}")
                break
            
            for i, product in enumerate(products):
                try:
                    product_data = self.parse_product_data(product)
                    all_products.append(product_data)
                    logger.info(f"Обработан товар {len(all_products)}: {product_data['Название'][:50]}...")
                    
                    if max_products and len(all_products) >= max_products:
                        logger.info(f"Достигнут лимит товаров: {max_products}")
                        break
                        
                except Exception as e:
                    logger.error(f"Ошибка обработки товара {i+1}: {e}")
            
            if max_products and len(all_products) >= max_products:
                break
                    
        logger.success(f"Всего обработано товаров: {len(all_products)}")
        return all_products
    
    def test_image_urls(self, product_data: Dict) -> str:
        """Тестирование доступности изображений"""
        product_id = product_data.get("Артикул", "")
        if not product_id:
            return ""
            
        current_links = product_data.get("Ссылки на изображения", "")
        if current_links:
            first_image = current_links.split(", ")[0]
            
            image_headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36',
                'Referer': 'https://www.wildberries.ru/',
                'Accept': 'image/webp,image/apng,image/*,*/*;q=0.8',
            }
            
            try:
                response = requests.head(first_image, headers=image_headers, timeout=5)
                if response.status_code == 200:
                    logger.info(f"Изображение работает: {first_image}")
                    return current_links
                else:
                    logger.warning(f"Изображение недоступно: {response.status_code}")
            except Exception as e:
                logger.error(f"Ошибка проверки изображения: {e}")
                
        return ""
    
    def save_to_excel(self, products: List[Dict], filename: str | None = None) -> str:
        """Сохранение в Excel файл"""
        if not filename:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"wildberries_catalog_{timestamp}.xlsx"
            
        try:
            df = pd.DataFrame(products)
            df.to_excel(filename, index=False, engine='openpyxl')
            logger.success(f"Данные сохранены в файл: {filename}")
            return filename
        except Exception as e:
            logger.error(f"Ошибка сохранения в Excel: {e}")
            return ""


if __name__ == "__main__":
    logger.remove()
    logger.add(
        lambda msg: print(msg, end=""),
        format="<green>{time:HH:mm:ss}</green> | <level>{level: <8}</level> | <level>{message}</level>",
        level="INFO"
    )
    logger.add(
        "parser.log",
        format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {message}",
        rotation="1 day", 
        level="DEBUG"
    )
    
    query = "пальто из натуральной шерсти"
    parser = WbCatalogParser(query=query)
    
    logger.info(f"Начинаем парсинг по запросу: '{query}'")
    products = parser.parse_catalog(max_pages=5)
    
    if products:
        filename = parser.save_to_excel(products)
        logger.success(f"Завершено! Найдено товаров: {len(products)}, файл: {filename}")
    else:
        logger.error("Товары не найдены")
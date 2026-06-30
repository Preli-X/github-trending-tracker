#!/usr/bin/env python3
"""
GitHub 热门项目爬虫
采集5个维度数据：本周新项目、今日最热、本周最热、本月最热、星数飙升
"""
import requests
import re
import json
import time
from datetime import datetime, timedelta
from bs4 import BeautifulSoup
import os

HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36',
    'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
    'Accept-Language': 'en-US,en;q=0.9',
}

LANG_COLORS = {
    'Python': '#3572A5', 'JavaScript': '#f1e05a', 'TypeScript': '#3178c6',
    'Rust': '#dea584', 'Go': '#00ADD8', 'Java': '#b07219', 'C++': '#f34b7d',
    'C': '#555555', 'Swift': '#F05138', 'Ruby': '#701516', 'PHP': '#4F5D95',
    'Shell': '#89e051', 'Dart': '#00B4AB', 'Kotlin': '#A97BFF', 'Lua': '#000080',
    'Vue': '#41b883', 'HTML': '#e34c26', 'CSS': '#563d7c', 'C#': '#178600',
    'Haskell': '#5e5086', 'Julia': '#a270ba', 'R': '#198CE7', 'Scala': '#c22d40',
    'Elixir': '#6e4a7e', 'Zig': '#ec915c', 'Jupyter Notebook': '#DA5B0B',
}


def parse_number(text):
    """解析 GitHub 数字，如 '17,483' -> 17483"""
    text = text.strip().replace(',', '').replace(' stars', '').replace(' forks', '')
    if 'k' in text.lower():
        return int(float(text.lower().replace('k', '')) * 1000)
    return int(text) if text.isdigit() else 0


def scrape_trending(since='daily', language=''):
    """爬取 GitHub Trending 页面"""
    url = f'https://github.com/trending/{language}?since={since}'
    print(f'  正在爬取 {url}')
    try:
        resp = requests.get(url, headers=HEADERS, timeout=30)
        resp.raise_for_status()
    except Exception as e:
        print(f'  爬取失败: {e}')
        return []

    soup = BeautifulSoup(resp.text, 'html.parser')
    articles = soup.find_all('article', class_='Box-row')
    results = []

    for i, article in enumerate(articles[:25]):
        try:
            # 项目名和描述
            h2 = article.find('h2', class_='h3')
            if not h2:
                continue
            link = h2.find('a')
            if not link:
                continue
            href = link.get('href', '').strip('/')
            parts = href.split('/')
            if len(parts) < 2:
                continue
            owner, name = parts[0], parts[1]
            full_name = f'{owner}/{name}'

            # 描述
            desc_tag = article.find('p', class_='col-9')
            description = desc_tag.get_text(strip=True) if desc_tag else ''

            # 编程语言
            lang_tag = article.find('span', {'itemprop': 'programmingLanguage'})
            language_name = lang_tag.get_text(strip=True) if lang_tag else 'N/A'

            # 总星数
            star_links = article.find_all('a', href=re.compile(f'/{re.escape(full_name)}/stargazers'))
            stars = 0
            for sl in star_links:
                text = sl.get_text(strip=True)
                if text and text[0].isdigit():
                    stars = parse_number(text)
                    break

            # Fork 数
            fork_links = article.find_all('a', href=re.compile(f'/{re.escape(full_name)}/forks'))
            forks = 0
            for fl in fork_links:
                text = fl.get_text(strip=True)
                if text and text[0].isdigit():
                    forks = parse_number(text)
                    break

            # 本周/今日增长
            growth = 0
            growth_text = article.get_text()
            growth_match = re.search(r'([\d,]+)\s+stars\s+this\s+(week|month|day)', growth_text)
            if growth_match:
                growth = parse_number(growth_match.group(1))

            # Built by 贡献者
            built_by = article.find_all('a', {'class': 'd-inline-block'})
            contributors = []
            for cb in built_by:
                img = cb.find('img', class_='avatar')
                if img and img.get('alt'):
                    contributors.append(img['alt'].lstrip('@'))

            # 语言颜色
            lang_color = LANG_COLORS.get(language_name, '#8b949e')

            results.append({
                'rank': i + 1,
                'full_name': full_name,
                'owner': owner,
                'name': name,
                'description': description,
                'language': language_name,
                'lang_color': lang_color,
                'stars': stars,
                'forks': forks,
                'growth': growth,
                'growth_type': 'week' if since == 'weekly' else ('month' if since == 'monthly' else 'day'),
                'contributors': contributors[:5],
                'url': f'https://github.com/{full_name}',
                'avatar_url': f'https://avatars.githubusercontent.com/{owner}',
            })
        except Exception as e:
            print(f'  解析第 {i+1} 个项目出错: {e}')
            continue

    print(f'  获取到 {len(results)} 个项目')
    return results


def scrape_new_projects():
    """爬取本周新建的热门项目（用 GitHub Search API）"""
    week_ago = (datetime.now() - timedelta(days=7)).strftime('%Y-%m-%d')
    url = f'https://api.github.com/search/repositories?q=created:%3E{week_ago}+stars:%3E50&sort=stars&order=desc&per_page=25'
    print(f'  正在查询本周新建项目...')
    try:
        resp = requests.get(url, headers={**HEADERS, 'Accept': 'application/vnd.github.v3+json'}, timeout=30)
        resp.raise_for_status()
        data = resp.json()
    except Exception as e:
        print(f'  查询失败: {e}')
        return []

    results = []
    for i, item in enumerate(data.get('items', [])[:25]):
        owner = item['owner']['login']
        created = item.get('created_at', '')
        days_old = 1
        if created:
            created_dt = datetime.fromisoformat(created.replace('Z', '+00:00'))
            days_old = max(1, (datetime.now().astimezone() - created_dt).days)

        results.append({
            'rank': i + 1,
            'full_name': item['full_name'],
            'owner': owner,
            'name': item['name'],
            'description': item.get('description', '') or '',
            'language': item.get('language') or 'N/A',
            'lang_color': LANG_COLORS.get(item.get('language', ''), '#8b949e'),
            'stars': item.get('stargazers_count', 0),
            'forks': item.get('forks_count', 0),
            'growth': item.get('stargazers_count', 0),
            'growth_type': 'total',
            'topics': (item.get('topics') or [])[:6],
            'created_at': created[:10] if created else '',
            'days_old': days_old,
            'stars_per_day': round(item.get('stargazers_count', 0) / days_old, 1),
            'url': item.get('html_url', ''),
            'avatar_url': f'https://avatars.githubusercontent.com/{owner}',
            'license': (item.get('license') or {}).get('spdx_id', 'N/A'),
            'open_issues': item.get('open_issues_count', 0),
            'watchers': item.get('watchers_count', 0),
        })
        time.sleep(0.5)  # 避免触发 rate limit

    print(f'  获取到 {len(results)} 个项目')
    return results


def main():
    print('=' * 50)
    print('GitHub 热门项目数据采集')
    print(f'时间: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}')
    print('=' * 50)

    all_data = {}

    # 1. 本周新建项目（Search API）
    print('\n[1/5] 本周新建项目')
    all_data['weekly_new'] = scrape_new_projects()

    # 2. 今日最热（Trending daily）
    print('\n[2/5] 今日最热项目')
    all_data['daily_hot'] = scrape_trending('daily')

    # 3. 本周最热（Trending weekly）
    print('\n[3/5] 本周最热项目')
    all_data['weekly_hot'] = scrape_trending('weekly')

    # 4. 本月最热（Trending monthly）
    print('\n[4/5] 本月最热项目')
    all_data['monthly_hot'] = scrape_trending('monthly')

    # 5. 星数飙升（本周新建 + 高增长）
    print('\n[5/5] 星数飙升项目')
    all_data['star_surging'] = scrape_trending('weekly')  # 本周趋势本身就是飙升

    # 元数据
    all_data['meta'] = {
        'updated_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'counts': {k: len(v) for k, v in all_data.items() if k != 'meta'},
    }

    # 保存
    output_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data.json')
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(all_data, f, ensure_ascii=False, indent=2)

    print(f'\n✅ 数据已保存到 {output_path}')
    print(f'   总计 {sum(v for k, v in all_data["meta"]["counts"].items())} 个项目')


if __name__ == '__main__':
    main()

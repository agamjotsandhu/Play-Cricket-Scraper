from __future__ import annotations
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.wait import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.action_chains import ActionChains
from selenium.common.exceptions import StaleElementReferenceException, TimeoutException
from selenium.webdriver.chrome.options import Options
from typing import List, Tuple
import re

driver = webdriver.Chrome()

def scrape_team_links(base_url: str) -> list[str]:
    driver.get(base_url)

    # Select all <a> tags inside the list
    elements = driver.find_elements(
        By.CSS_SELECTOR,
        ".w-organisation-teams__association-teams-list a.w-organisation-teams__association-teams-item-link"
    )
    links = [el.get_attribute("href") for el in elements]

    return links



def round_match_links_getter(LINK, round_number):
    driver.get(LINK)

    # Wait until the fixture sections (with headers) load
    fixture_sections = WebDriverWait(driver, 10).until(
        EC.presence_of_all_elements_located(
            (By.CSS_SELECTOR, "li.w-fixtures-listing__item")
        )
    )

    for section in fixture_sections:
        # Check if this section header matches the round number
        try:
            header = section.find_element(By.CSS_SELECTOR, "h3.w-fixtures-listing__section-header span").text
        except:
            continue  # Skip if no header

        if header.strip() == f"Round {round_number}":
            # Inside this section, grab all match links
            return section.find_elements(By.CSS_SELECTOR, "a.o-play-match-card__link")

    # If no section found, return empty
    return []


def round_match_links(LINK, round_number):
    inner_matches = round_match_links_getter(LINK, round_number)

    match_names = []
    urls = []

    for a in inner_matches:
        # Extract home and away team names
        home_team = a.find_element(By.CSS_SELECTOR, ".o-play-match-card__team--home .o-play-match-card__team-name").text
        away_team = a.find_element(By.CSS_SELECTOR, ".o-play-match-card__team--away .o-play-match-card__team-name").text
        
        # Format "Home V Away"
        match_names.append(f"{home_team} V {away_team}")

        # Extract URL
        urls.append(a.get_attribute("href"))

    # print(f"match_names: {match_names}")
    # print(f"urls: {urls}")

    return match_names, urls

def scrape_ball_by_ball(match_url: str) -> List[List]:
    wait = WebDriverWait(driver, 10)
    driver.get(match_url)

    # Match status: skip if ABANDONED or UPCOMING
    status_el = wait.until(
    EC.visibility_of_element_located(
        (By.CSS_SELECTOR, "span.o-content-meta__tag-match-status--completed")
    )
    )

    status_text = status_el.text.strip()
    print(status_text)
    if ("ABANDONED" in status_text) or ("UPCOMING" in status_text): 
        return
    
    # Grade: extract 1st/2nd/3rd/4th
    grade_elems = wait.until(
        EC.presence_of_all_elements_located((By.CSS_SELECTOR, ".o-play-match-card__team-name"))
    )
    grade_text = " ".join([e.text for e in grade_elems if e.text]).strip()
    m_grade = re.search(r"\b(1st|2nd|3rd|4th)\b", grade_text, flags=re.I)
    grade = m_grade.group(1).lower().replace("xi", "").strip() if m_grade else ""

    # Ball-by-ball tab
    try: 
        wait.until(EC.element_to_be_clickable((By.ID, "tab-ball-by-ball"))).click()
    except:
        return 

    # Innings toggles
    toggle_group = wait.until(
        EC.presence_of_element_located((By.CSS_SELECTOR, "fieldset.o-toggle.js-toggle[name='innings']"))
    )

    toggle_labels = toggle_group.find_elements(By.CSS_SELECTOR, ".o-toggle__option label.o-toggle__label")
    toggle_inputs = toggle_group.find_elements(By.CSS_SELECTOR, ".o-toggle__option input.o-toggle__input")

    if len(toggle_labels) < 2 or len(toggle_inputs) < 2:
        raise RuntimeError("Expected two innings toggles.")

    team_a = toggle_labels[0].find_elements(By.TAG_NAME, "span")[0].text.strip()
    team_b = toggle_labels[1].find_elements(By.TAG_NAME, "span")[0].text.strip()

    matchup = f"{team_a} vs {team_b}"
    print(matchup)
    opposition = next(team for team in re.findall(r"\b[A-Z]{2,3}\b", matchup) if team != "ESS")

    all_rows: List[List] = []
    over_rows: List[List] = []
    all_scores: List[List] = []

    def scrape_innings(current_batting: str) -> tuple[list[list], list[list], list[list]]:
        """
        One pass per innings:
        - returns (ball_rows, over_rows)
        """
        
        wait.until(
            EC.presence_of_element_located((By.CSS_SELECTOR, "article.w-play-match-centre-ballbyball__over"))
        )

        over_blocks = driver.find_elements(By.CSS_SELECTOR, "article.w-play-match-centre-ballbyball__over")

        ball_rows: list[list] = []
        over_rows: list[list] = []
        scores_rows: list[str] = []

        for over in over_blocks:
            # --- over number ---
            over_h3 = over.find_element(By.CSS_SELECTOR, "h3.w-play-match-centre-ballbyball__over-title").text
            m_over = re.search(r"Over\s+(\d+)", over_h3, flags=re.I)
            over_num = int(m_over.group(1)) if m_over else -1

            # --- runs / wickets (default to "0" if missing) ---
            runs_els = over.find_elements(
                By.CSS_SELECTOR,
                "p.w-play-match-centre-ballbyball__runs-wickets span.w-play-match-centre-ballbyball__runs"
            )
            runs_over = (runs_els[0].text.strip() if runs_els and runs_els[0].text else "0")

            wickets_els = over.find_elements(
                By.CSS_SELECTOR,
                "p.w-play-match-centre-ballbyball__runs-wickets span.w-play-match-centre-ballbyball__wickets"
            )
            wickets_over = (wickets_els[0].text.strip() if wickets_els and wickets_els[0].text else "0")

            # --- optional bowler from over-summary if present ---
            bowler_summary = ""
            try:
                summary_text = over.find_element(
                    By.CSS_SELECTOR,
                    "li.w-play-match-centre-ballbyball__entry--over-summary .w-play-match-centre-ballbyball__content",
                ).text.strip()
                m_bowler = re.search(r"Bowler:\s*([^\.]+)\.", summary_text, flags=re.I)
                if m_bowler:
                    bowler_summary = m_bowler.group(1).strip()
            except Exception:
                pass

            # --- entries in this over ---
            entries = over.find_elements(
                By.CSS_SELECTOR,
                "ul.w-play-match-centre-ballbyball__balls > li.w-play-match-centre-ballbyball__entry"
            )

            first_ball_msg = ""  # for over-level bowler extraction

            for li in entries:
                cls = li.get_attribute("class") or ""
                if "w-play-match-centre-ballbyball__entry--over-summary" in cls:
                    continue

                wicket_flag = 1 if ("--out" in cls) else 0

                # extras flag (keep your logic)
                extras_flag = 0
                try:
                    stat_icon = li.find_element(By.CSS_SELECTOR, ".w-play-match-centre-ballbyball__entry--stat")
                    icon_cls = stat_icon.get_attribute("class") or ""
                    extras_flag = 1 if any(k in icon_cls for k in
                                        ["entry--stat-wide", "entry--stat-noball",
                                            "entry--stat-bye", "entry--stat-leg-bye", "entry--stat-penalty"]) else 0
                except Exception:
                    extras_flag = 0

                # --- message: be robust across both markup variants you used ---
                msg = ""
                msg_els = li.find_elements(By.CSS_SELECTOR, "p.w-play-match-centre-ballbyball__entry--message")
                if msg_els and msg_els[0].text:
                    msg = msg_els[0].text.strip()
                else:
                    content_els = li.find_elements(By.CSS_SELECTOR, ".w-play-match-centre-ballbyball__content")
                    if content_els and content_els[0].text:
                        msg = content_els[0].text.strip()

                if msg and not first_ball_msg:
                    first_ball_msg = msg

                # batsman from "X to Y :" if present
                batsman = ""
                m_bb = re.search(r"^\s*([^:]+?)\s+to\s+([^:]+?)\s*:", msg)
                if m_bb:
                    batsman = m_bb.group(2).strip()

                # bowler for the BALL (don’t let extract_bowler explode your scrape)
                bowler_for_ball = ""
                if msg:
                    try:
                        bowler_for_ball = extract_bowler(msg)
                    except Exception:
                        bowler_for_ball = ""

                dismissal = extract_dismissal_type(msg)

                runs = extract_runs_to_batsman(li, msg)
                wides = extract_wides(msg)
                noballs = extract_noballs(msg)
                byes = extract_byes(msg)
                legbyes = extract_leg_byes(msg)

                ball_rows.append(
                    [
                        grade,
                        matchup,
                        opposition,
                        current_batting,
                        over_num,
                        bowler_for_ball,
                        batsman,
                        runs,
                        wides,
                        noballs,
                        byes,
                        legbyes,
                        wicket_flag,
                        dismissal
                    ]
                )

            # --- bowler for OVER uses the original logic: first real ball message ---
            bowler_for_over = ""
            if first_ball_msg:
                try:
                    bowler_for_over = extract_bowler(first_ball_msg)
                except Exception:
                    bowler_for_over = ""
            if not bowler_for_over and bowler_summary:
                bowler_for_over = bowler_summary

            over_rows.append(
                [
                    grade,
                    matchup,
                    opposition,
                    current_batting,
                    over_num,
                    bowler_for_over,
                    runs_over,
                    wickets_over
                ]
            )

    
        return ball_rows, over_rows

    # innings A
    # total scores
    try: 
        team_name, scores = toggle_labels[0].text.strip().split("\n")
        total_wickets, total_runs = scores.split("-")
    except:
        team_name, total_runs = toggle_labels[0].text.strip().split("\n")
        total_wickets = "10"

    scores_a = [grade, matchup, opposition, team_name, total_runs, total_wickets]
    all_scores.append(scores_a)

    # balls and overs
    try: 
        wait.until(EC.element_to_be_clickable(toggle_labels[0])).click()
        wait.until(lambda d: toggle_inputs[0].get_attribute("aria-checked") in ("true", "True"))
        balls_a, overs_a = scrape_innings(team_a)
        all_rows.extend(balls_a)
        over_rows.extend(overs_a)
    except:
        balls_a, overs_a = [], []
        all_rows.extend(balls_a)
        over_rows.extend(overs_a)

    # innings B
    # scores
    try: 
        team_name, scores = toggle_labels[1].text.strip().split("\n")
        total_wickets, total_runs = scores.split("-")
    except:
        team_name, total_runs = toggle_labels[1].text.strip().split("\n")
        total_wickets = "10"
    
    scores_b = [grade, matchup, opposition, team_name, total_runs, total_wickets]
    all_scores.append(scores_b)

    # balls and overs
    try: 
        wait.until(EC.element_to_be_clickable(toggle_labels[1])).click()
        wait.until(lambda d: toggle_inputs[1].get_attribute("aria-checked") in ("true", "True"))
        balls_b, overs_b = scrape_innings(team_b)
        all_rows.extend(balls_b)
        over_rows.extend(overs_b)
    except: 
        balls_b, overs_b = [], []
        all_rows.extend(balls_b)
        over_rows.extend(overs_b)


    print(f"balls: {len(all_rows)}, overs: {len(over_rows)}, scores: {len(all_scores)}")
    return all_rows, over_rows, all_scores


# -----------------------------
# Helpers
# -----------------------------
def extract_runs_to_batsman(li, msg_text: str) -> int:
    """
    Returns runs credited to the batting side for this ball, including EXTRAS.
    Handles: 1/2/3/4/6, wides (wd/wide/wides), no-balls (nb/no ball),
             byes (b/bye/byes), leg-byes (lb/leg bye/leg byes), penalty.
    """
    # 1) If a numeric stat is present in the <p ...entry--stat ...> node, trust it.
    try:
        p = li.find_element(By.CSS_SELECTOR, "p.w-play-match-centre-ballbyball__entry--stat")
        txt = p.text.strip()
        if txt.isdigit():
            return int(txt)
    except Exception:
        pass

    # 2) Dot-ball icon -> 0
    try:
        li.find_element(By.CSS_SELECTOR, ".w-play-match-centre-ballbyball__entry--dot")
        return 0
    except Exception:
        pass

    s = (msg_text or "").lower().strip()

    # 3) Explicit no run
    if re.search(r"\bno\s*run\b", s, flags=re.I):
        return 0

    # 4) Generic "N run(s)" pattern
    m_num = re.search(r"\b(\d+)\s+run(s)?\b", s, flags=re.I)
    if m_num:
        return int(m_num.group(1))

    # 6) Wicket messages without runs -> 0
    if "out!" in s or "dismissed" in s:
        return 0

    # 7) Fallback
    return 0

def extract_wides(msg_text: str) -> int:
    s = (msg_text or "").lower().strip()
    total = 0

    for m in re.finditer(
        r"\b(\d+)\s*(?:wd|wide|wides)\b",
        s,
        flags=re.I,
    ):
        total += int(m.group(1))

    return total

def extract_noballs(msg_text: str) -> int:
    s = (msg_text or "").lower().strip()
    total = 0

    for m in re.finditer(
        r"\b(\d+)\s*(?:nb|no\s*-?\s*ball)\b",
        s,
        flags=re.I,
    ):
        total += int(m.group(1))

    return total

def extract_byes(msg_text: str) -> int:
    s = (msg_text or "").lower().strip()
    total = 0

    for m in re.finditer(
        r"\b(\d+)\s*(?:b|bye(?:s)?)\b",
        s,
        flags=re.I,
    ):
        total += int(m.group(1))

    return total

def extract_leg_byes(msg_text: str) -> int:
    s = (msg_text or "").lower().strip()
    total = 0

    for m in re.finditer(
        r"\b(\d+)\s*(?:lb|leg\s*-?\s*bye(?:s)?)\b",
        s,
        flags=re.I,
    ):
        total += int(m.group(1))

    return total



def extract_dismissal_type(msg: str) -> str:
    """
    Returns dismissal type:
    'Bowled', 'Caught', 'LBW', 'Run out', 'Stumped'
    or '' if not determinable.
    """
    s = (msg or "").strip()

    m = re.search(r"Out!\s*([^.]+)\.", s, flags=re.I)
    if not m:
        return ""

    raw = m.group(1).strip().lower()

    if re.search(r"\bbowled\b", raw, flags=re.I):
        return "Bowled"
    if re.search(r"\bcaught\b", raw, flags=re.I):
        return "Caught"
    if re.search(r"\bstumped\b", raw, flags=re.I):
        return "Stumped"
    if re.search(r"\brun\s*out\b", raw, flags=re.I):
        return "Run out"
    if re.search(r"\blbw\b", raw, flags=re.I) or re.search(r"leg\s*before\s*wicket", raw, flags=re.I):
        return "LBW"

    return ""

def extract_bowler(msg: str) -> str:
    """
    Extract bowler name from PlayHQ ball-by-ball message.

    Rules:
      - Explicitly branch on wicket vs non-wicket messages
      - Return ONLY the bowler name (e.g., "J Sullivan")
      - Never return "runout"
      - Never return "Out! Caught. J Sullivan"
      - Raise if no bowler can be found
    """
    s = (msg or "").strip()

    # ---------------------------
    # WICKET BALL
    # ---------------------------
    if s.startswith("Out!"):
        # Typical format:
        # "Out! Caught. J Sullivan to A Player"
        # "Out! Bowled. J Sullivan to A Player"

        m = re.search(r"Out!\s*[^.]*\.\s*(.+)", s, flags=re.I)
        if not m:
            raise Exception(f"No bowler found in wicket message: {msg}")

        tail = m.group(1).strip()

        # Extract bowler from "Bowler to Batsman"
        m_bowler = re.search(r"^(.+?)\s+to\s+", tail, flags=re.I)
        if m_bowler:
            return m_bowler.group(1).strip()

        # If wicket text but no "to" pattern (e.g. pure run out)
        raise Exception(f"No bowler found in wicket message: {msg}")

    # ---------------------------
    # NON-WICKET BALL
    # ---------------------------
    else:
        # Typical format:
        # "J Sullivan to A Player : 1 run"
        m = re.search(r"^\s*(.+?)\s+to\s+.+?(?:\s*:|$)", s, flags=re.I)
        if m:
            return m.group(1).strip()

        raise Exception(f"No bowler found in non-wicket message: {msg}")

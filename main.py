import data_scraping as ds
import data_uploading as du
import data_augmentation as da
import pandas as pd

SA_JSON = "/Users/agamjotsandhu/Desktop/KPI analyser/credentials.json"
SPREADSHEET_URL = "https://docs.google.com/spreadsheets/d/1gTbhS70aDUPKOhNJvlEM5TogjcGmvUb4-iSrMV_yhAY/edit"
ROUND = 1

grade_links = ["https://play.cricket.com.au/grade/4069a25a-cf4d-4ebb-8190-5f7a4cabd4d7?teamId=2464e2d8-475b-4ace-b199-7f2011e4b43b&tab=matches",    
               "https://play.cricket.com.au/grade/2226702c-82de-456a-b0ad-17e31e94a291?teamId=8e8a38a8-f40d-4e74-bd71-edacfc8e913c&tab=matches",
               #"https://play.cricket.com.au/grade/d9da39c6-9180-4257-8a00-a65450a548fb?teamId=6c48e62b-c95a-4198-a0cc-094ab23e44e1&tab=matches",
               #"https://play.cricket.com.au/grade/31787ef0-778b-47d7-8126-68dae30baa0f?teamId=0d44630e-c724-4587-81d1-5ea8ca82c114&tab=matches"
               ]


for ROUND in range(12, 14):
    master_rows_ball_by_ball = []
    master_rows_overs = []
    master_rows_scores = []

    for grade_link in grade_links:
        match_names, match_links = ds.round_match_links(grade_link, ROUND)

        print(f"Round {ROUND}, {match_names[0]}")
        for match_link in match_links:
                group = ds.scrape_ball_by_ball(match_link)

                if not group:
                    continue

                ball_rows = group[0]
                print(f"  Scraped {len(ball_rows)} ball by ball rows")
                over_rows = group[1]
                print(f"  Scraped {len(over_rows)} over rows")
                scores = group[2]
                print(f"  Scraped {len(scores)} score rows")

                master_rows_ball_by_ball.extend(ball_rows)
                master_rows_overs.extend(over_rows)
                master_rows_scores.extend(scores)

    # Build DataFrame
    cols = ["grade", "matchup", "opposition", "current_batting", "over_num", "bowler_for_row", "batsman", "runs", "wides", "noballs", "byes", "legbyes", "wicket_flag", "dismissal"]
    master_df_ball_by_ball = pd.DataFrame(master_rows_ball_by_ball, columns=cols)

    cols = ["grade", "matchup", "opposition", "current_batting","over_num", "bowler_for_row", "runs", "wickets"]
    master_df_overs = pd.DataFrame(master_rows_overs, columns = cols)

    cols = ["grade", "matchup", "opposition", "batting_team", "total_runs", "total_wickets"]
    master_df_scores= pd.DataFrame(master_rows_scores, columns = cols)

    # Add round column at the front
    master_df_ball_by_ball.insert(0, "round", ROUND)
    master_df_overs.insert(0, "round", ROUND)
    master_df_scores.insert(0, "round", ROUND)

    # Add ball by ball metrics
    master_df_ball_by_ball = da.add_ball_by_ball_metrics(master_df_ball_by_ball)

    # Export
    master_df_ball_by_ball.to_csv("ball_by_ball.csv", index=False)
    master_df_overs.to_csv("overs.csv", index = False)
    master_df_scores.to_csv("scores.csv", index = False)

    du.upload_csv_append_ballbyball(SA_JSON, SPREADSHEET_URL, "ball_by_ball.csv")
    du.upload_csv_append_overs(SA_JSON, SPREADSHEET_URL, "overs.csv")
    du.upload_csv_append_scores(SA_JSON, SPREADSHEET_URL, "scores.csv")

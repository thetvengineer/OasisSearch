USE oasis_search;

-- MySQL / MariaDB import for the KATU story and video search index.
-- Run this from a MySQL client that has LOCAL INFILE enabled.
-- If the CSV is in a different location, update the path below.

CREATE TABLE IF NOT EXISTS `katu_story_video_search_index` (
  `story_title` LONGTEXT NULL,
  `oasis_story_id` VARCHAR(64) NULL,
  `duration` VARCHAR(32) NULL,
  `media_status` VARCHAR(64) NULL,
  `last_updated` VARCHAR(40) NULL,
  `external_media_id` LONGTEXT NULL,
  `external_title` LONGTEXT NULL,
  `content_format` LONGTEXT NULL,
  `archive_video_copies_listed` INT UNSIGNED NULL,
  `unique_video_filenames` INT UNSIGNED NULL,
  `video_filenames` LONGTEXT NULL,
  `video_path_references` LONGTEXT NULL,
  `database_file_locations` LONGTEXT NULL,
  `archive_references` LONGTEXT NULL,
  `video_formats` LONGTEXT NULL,
  `exact_asset_filename_matches` INT UNSIGNED NULL,
  `match_basis` VARCHAR(255) NULL,
  `story_script_text` LONGTEXT NULL,
  KEY `idx_oasis_story_id` (`oasis_story_id`(64)),
  FULLTEXT KEY `ft_story_search` (`story_title`, `external_title`, `story_script_text`)
) ENGINE=InnoDB DEFAULT CHARACTER SET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

LOAD DATA LOCAL INFILE '/data1/KATU_Story_Video_Search_Index.csv'
INTO TABLE `katu_story_video_search_index`
CHARACTER SET utf8mb4
FIELDS TERMINATED BY ',' OPTIONALLY ENCLOSED BY '"' ESCAPED BY '"'
LINES TERMINATED BY '\n'
IGNORE 1 LINES;


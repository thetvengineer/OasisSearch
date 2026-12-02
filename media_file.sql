CREATE TABLE IF NOT EXISTS `media_file` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `filename` VARCHAR(255) NOT NULL,
  `relative_path` LONGTEXT NOT NULL,
  `path_sha256` BINARY(32) NOT NULL,
  `file_size` BIGINT UNSIGNED NOT NULL,
  `modified_at` DATETIME NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_media_path_sha256` (`path_sha256`),
  KEY `idx_media_filename` (`filename`)
) ENGINE=InnoDB DEFAULT CHARACTER SET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

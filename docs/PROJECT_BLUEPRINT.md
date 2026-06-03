# Doogee Knowledge Chatbot Blueprint

## 1. Project Purpose

The goal is to build a local-first AI chatbot that demonstrates how Doogee could turn its public website, product catalog, blog content, product images, specs, marketing claims, support information, and buying guides into a searchable knowledge powerhouse.

This is not just a generic chatbot. It should act like a Doogee product expert that can answer customer questions, recommend devices, compare products, retrieve images, summarize blog/news content, explain specs, and guide users toward the right product category with minimal manual intervention.

Development will start with local Ollama models only. Hosted or commercial models can be added later as optional production upgrades.

## 2. Core Rules

- No application code should be written until the architecture, scraping plan, data model, and folder structure are agreed.
- The project must stay modular. Scraping, cleaning, tagging, embedding, retrieval, chat generation, image lookup, and UI should be separable.
- Documentation belongs in `docs/`.
- Temporary experiments, raw scratch files, and unrelated artifacts should not live in the clean project structure.
- The scraper should be developed as a user-run tool. The user should be able to run it locally to refresh the knowledge base.
- The chatbot should cite or trace answers back to source URLs where possible.
- The system should support both semantic search and tag/filter search.

## 3. What The Website Contains

Initial review of `https://www.doogee.com/` and `https://www.doogee.com/blogs/all` shows these major knowledge areas:

- Company positioning: world-leading rugged phone brand, 50M+ global customers, 100+ markets, 16 years in smart devices.
- Product categories: rugged phones, tablets, smartphones, smartwatches, headphones, speakers, accessories, warranty products.
- Rugged phone families: V Max Series, S Series, Blade Series, Fire Series, phone with outdoor tools.
- Tablet categories: 12 inch and up, 10 to 12 inch, learning tablets, work tablets.
- Active marketing products: V Max Plus, S200X, V Max Play, V40 Pro, Anywise W1 Pro, S200 Ultra, S200 Plus, V Max LR.
- Blog/news center: 52 posts covering tablets, rugged phones, waterproof headphones, budget phones, buying guides, outdoor/camping use, and accessories.
- Commerce content: prices, variants, colors, plugs/regions, availability, sold-out status, discounts, add-ons.
- Trust/support content: warranty, shipping, 24/7 support, secure payments.
- Social proof: customer testimonials and press mentions from ZDNET, TechRadar, GSMArena, and Android Authority.

The site appears to be Shopify-based. `robots.txt` allows public crawling of products, collections, pages, policies, and blogs. It also exposes read-only public endpoints like product JSON and Atom blog feeds, which should make the scraper more stable than visual-only scraping.

## 4. MVP Outcome

The MVP should answer questions like:

- "Show me all Android rugged phones."
- "Which Doogee phones have the biggest battery?"
- "Recommend a budget rugged phone."
- "Which products are good for camping?"
- "Which tablets are best for students?"
- "Compare S200X and V Max Play."
- "Show me images of V Max Plus."
- "What blog posts explain how to choose a rugged phone?"
- "Which products have Android 15 or Android 16?"
- "Which Doogee devices support 5G?"
- "Do you have waterproof headphones?"
- "What does Doogee say about warranty and shipping?"

## 5. Recommended Architecture

The system should be built as a retrieval-augmented generation app with two retrieval paths:

1. Structured retrieval for exact filters, such as product category, battery size, Android version, price range, product family, color, stock status, and image lookup.
2. Semantic retrieval for natural language questions, such as "best phone for construction workers" or "tablet for students and online classes."

High-level modules:

- Scraper: collects public content from the Doogee website.
- Normalizer: converts scraped HTML/JSON/feed data into clean structured records.
- Tagger: applies product, feature, audience, use-case, and marketing tags.
- Asset mapper: associates products and articles with image URLs and local cached image metadata.
- Embedding pipeline: chunks clean text and creates embeddings using local Ollama embedding models.
- Vector store: stores embeddings for semantic search.
- Structured store: stores product specs, tags, prices, images, source URLs, and article metadata.
- Retriever: combines tag filters, keyword lookup, semantic search, and product image lookup.
- Chat engine: uses an Ollama chat model to produce grounded answers.
- UI/API: exposes the chatbot to users through a clean interface.

## 6. Ollama Model Strategy

Development phase should use only Ollama models.

Recommended local model roles:

- Chat model: Qwen or DeepSeek family through Ollama, depending on local machine performance.
- Embedding model: a local Ollama embedding model such as `nomic-embed-text` or another strong local embedding model.
- Tagging/classification model: same chat model at first, later separated if needed.

The project should support model swapping through configuration, not hardcoded model names.

Example model configuration concept:

- `CHAT_MODEL=qwen-or-deepseek-local-model`
- `EMBEDDING_MODEL=local-embedding-model`
- `TAGGING_MODEL=same-as-chat-model-in-mvp`

## 7. Scraper Strategy

The scraper should be user-run from the local machine. It should not depend on manual browser interaction.

Public sources to collect:

- Homepage: brand claims, featured products, testimonials, press mentions, service promises.
- Product catalog: all products, variants, prices, images, descriptions, handles, product type, tags, availability.
- Product pages: full specs, descriptions, feature sections, images, compatibility, accessories, color/region variants.
- Collections: rugged phones, tablets, smartphones, smartwatches, headphones, speakers, accessories, and sub-collections.
- Blog/news: all posts from `https://www.doogee.com/blogs/all`, including post title, URL, publish date, content, images, internal product links, and article topic.
- Static pages: about/company information, warranty, shipping, support, contact, policies, FAQs if present.
- Media assets: product images, article images, alt text, image source URLs, and image-product relationships.
- Reviews/testimonials: homepage testimonials and any product-page reviews visible in public HTML.
- Press mentions: names of publications, quoted claims, linked pages if available.

Preferred collection order:

1. Read `robots.txt`.
2. Try sitemap/feed/API sources where available.
3. Crawl public collection and blog pagination.
4. Visit each discovered product/article/page URL.
5. Extract content into raw snapshots.
6. Normalize into structured records.
7. Apply tags.
8. Build embeddings.
9. Generate validation reports.

The scraper must avoid checkout/cart/account/admin areas and any transactional behavior.

## 8. Proposed Data Model

Product record:

- `id`
- `handle`
- `title`
- `family`
- `category`
- `sub_category`
- `short_description`
- `full_description`
- `specs`
- `features`
- `price`
- `compare_at_price`
- `currency`
- `availability`
- `variants`
- `colors`
- `regions`
- `images`
- `source_url`
- `collection_urls`
- `tags`
- `created_at`
- `updated_at`

Article/news record:

- `id`
- `handle`
- `title`
- `published_at`
- `updated_at`
- `author`
- `summary`
- `content`
- `mentioned_products`
- `mentioned_categories`
- `images`
- `source_url`
- `tags`

Image record:

- `id`
- `url`
- `local_path`
- `alt_text`
- `source_page`
- `related_product`
- `related_article`
- `image_type`
- `tags`

Knowledge chunk record:

- `id`
- `source_type`
- `source_id`
- `source_url`
- `title`
- `chunk_text`
- `chunk_index`
- `tags`
- `embedding_id`

## 9. Recommended Folder Structure

This is the proposed future structure. Only `docs/` should exist during the planning phase.

```text
Doogee_chatbot/
├─ docs/
│  ├─ PROJECT_BLUEPRINT.md
│  ├─ SCRAPER_PLAN.md
│  ├─ DATA_MODEL.md
│  ├─ TAG_TAXONOMY.md
│  └─ OLLAMA_MODEL_NOTES.md
├─ app/
│  ├─ api/
│  ├─ chat/
│  ├─ retrieval/
│  └─ ui/
├─ scraper/
│  ├─ sources/
│  ├─ parsers/
│  ├─ normalizers/
│  ├─ taggers/
│  └─ runners/
├─ data/
│  ├─ raw/
│  ├─ processed/
│  ├─ images/
│  ├─ indexes/
│  └─ reports/
├─ config/
├─ tests/
└─ scripts/
```

Rules for tidiness:

- `docs/` contains all planning and design documents.
- `data/raw/` contains scraped snapshots only.
- `data/processed/` contains cleaned JSON records.
- `data/images/` contains cached image assets or image manifests.
- `data/indexes/` contains vector and search indexes.
- `data/reports/` contains scrape summaries and validation outputs.
- Experimental notebooks, one-off files, and throwaway research should stay outside the project unless promoted into docs or code.

## 10. Retrieval Behavior

The chatbot should decide which retrieval path to use based on the question.

Structured examples:

- "all Android 16 phones" uses exact tags/spec filters.
- "phones under $300" uses price filters.
- "large battery phones" uses battery tags and mAh thresholds.
- "show V Max Play images" uses product-image mapping.

Semantic examples:

- "best phone for camping" searches blogs, rugged phone features, battery, durability, waterproofing, projector, GPS, flashlight, and outdoor-tool tags.
- "tablet for students" searches tablet articles, learning tablet collection, stylus, keyboard, battery, display, and price.
- "why choose a rugged phone" searches blog posts and product claims.

Hybrid examples:

- "compare budget rugged phones for construction workers" uses category + price + use-case tags + semantic ranking.
- "best Android tablet for movies under $300" uses category + OS + price + display/audio/battery tags.

## 11. Tag Taxonomy

Tags should be broad enough to support customer questions, marketing queries, and product filtering. Tags should be stored as normalized slugs plus human-readable names.

### Brand And Source Tags

- `doogee`
- `official_website`
- `homepage`
- `product_page`
- `collection_page`
- `blog_post`
- `news`
- `buying_guide`
- `comparison_article`
- `how_to_article`
- `press_mention`
- `testimonial`
- `customer_review`
- `support_page`
- `policy_page`
- `warranty_page`
- `shipping_page`
- `faq`
- `promotion`
- `discount`
- `pre_order`
- `new_product`
- `featured_product`
- `hot_product`
- `sold_out`
- `in_stock`

### Product Category Tags

- `rugged_phone`
- `smartphone`
- `android_phone`
- `tablet`
- `android_tablet`
- `smartwatch`
- `headphones`
- `waterproof_headphones`
- `bone_conduction_headphones`
- `running_headphones`
- `swimming_headphones`
- `speaker`
- `bluetooth_speaker`
- `accessory`
- `charger`
- `warranty_product`
- `bundle`
- `gift`
- `protective_case`
- `screen_protector`
- `keyboard`
- `mouse`
- `stylus`
- `tablet_cover`

### Product Family Tags

- `v_max_series`
- `s_series`
- `blade_series`
- `fire_series`
- `outdoor_tool_phone`
- `tab_series`
- `u_series`
- `t_series`
- `anywise_series`
- `bonebeat_series`
- `boneair_series`
- `field_series`
- `v_pad_series`

### Product Name Tags

- `v_max_plus`
- `v_max_2`
- `v_max_2_pro`
- `v_max_play`
- `v_max_lr`
- `v40_pro`
- `s300`
- `s300_pro`
- `s200x`
- `s200`
- `s200_ultra`
- `s200_plus`
- `s200_max`
- `blade10`
- `blade10_power`
- `blade10_energy`
- `blade_10_pro_energy`
- `blade_10_ultra_energy`
- `blade_gt`
- `blade_gt_play`
- `blade_gt_pro`
- `blade_gt_ultra`
- `blade20`
- `blade20_max`
- `blade20_play`
- `blade20_pro`
- `blade20_turbo`
- `blade20_ultra`
- `dk10`
- `dk10_pro`
- `tab_e3`
- `tab_e3_max`
- `tab_e3_pro`
- `tab_g5`
- `tab_g6_plus`
- `tab_g6_max`
- `tab_a9_pro_plus`
- `tab_e3_max`
- `u10`
- `u10_kid`
- `u11`
- `u11_pro`
- `u13`
- `t40_pro`
- `v_pad`
- `anywise_w1`
- `anywise_w1_lite`
- `anywise_w1_pro`
- `bonebeat_run`
- `bonebeat_run_digital`
- `bonebeat_run_ray`
- `bonebeat_swim`
- `bonebeat_swim_lite`
- `bonebeat_swim_ray`
- `boneair_swim`
- `field_echo`
- `field_pulse`
- `doogee_65w_gan_fast_charger`

### Operating System Tags

- `android`
- `android_14`
- `android_15`
- `android_16`
- `gemini_ai`
- `ai_features`
- `stock_android`
- `clean_android`
- `android_tablet_os`
- `android_phone_os`

### Network And Connectivity Tags

- `5g`
- `4g`
- `lte`
- `dual_sim`
- `wifi`
- `bluetooth`
- `gps`
- `dual_band_gps`
- `offline_maps`
- `nfc`
- `usb_c`
- `fast_charging`
- `120w_fast_charge`
- `66w_fast_charge`
- `wireless_audio`

### Performance Tags

- `high_performance`
- `budget_performance`
- `gaming`
- `multitasking`
- `productivity`
- `octa_core`
- `dimensity_8300`
- `dimensity_7400`
- `dimensity_7300`
- `dimensity_7050`
- `helio_g100`
- `large_ram`
- `extended_ram`
- `36gb_ram`
- `30gb_ram`
- `20gb_ram`
- `16gb_ram`
- `12gb_ram`
- `512gb_storage`
- `256gb_storage`
- `expandable_storage`
- `2tb_expandable_storage`

### Battery And Power Tags

- `large_battery`
- `mega_battery`
- `long_battery_life`
- `all_day_battery`
- `multi_day_battery`
- `22000mah`
- `20500mah`
- `13500mah`
- `11000mah`
- `10100mah`
- `8800mah`
- `8680mah`
- `8580mah`
- `5150mah`
- `fast_charge`
- `power_bank_phone`
- `outdoor_power`
- `battery_endurance`

### Rugged And Durability Tags

- `rugged`
- `military_grade`
- `waterproof`
- `dustproof`
- `shockproof`
- `drop_resistant`
- `outdoor_ready`
- `construction_ready`
- `industrial_use`
- `field_work`
- `tough_design`
- `durable_body`
- `heavy_duty`
- `adventure_ready`
- `camping_ready`
- `hiking_ready`
- `worksite_phone`
- `survival_phone`
- `weather_resistant`
- `ip68`
- `ip69k`
- `mil_std`

### Display Tags

- `large_display`
- `small_display`
- `rear_display`
- `amoled_rear_display`
- `square_rear_screen`
- `dynamic_rear_display`
- `high_refresh_rate`
- `90hz_display`
- `120hz_display`
- `2k_display`
- `2_1k_display`
- `2_4k_display`
- `ips_display`
- `uhd_display`
- `eye_protection`
- `dark_mode`
- `touchscreen`
- `tablet_display`
- `phone_display`
- `14_inch`
- `13_4_inch`
- `13_inch`
- `12_inch`
- `11_inch`
- `10_1_inch`

### Camera And Imaging Tags

- `camera_phone`
- `triple_camera`
- `ai_camera`
- `200mp_camera`
- `pro_imaging`
- `night_vision`
- `outdoor_photography`
- `camping_photography`
- `worksite_photography`
- `video_recording`
- `front_camera`
- `rear_camera`
- `tablet_camera`

### Special Feature Tags

- `projector_phone`
- `portable_projector`
- `autofocus_projector`
- `480p_projector`
- `laser_measure`
- `40m_laser_precision`
- `flashlight`
- `bright_flashlight`
- `breathing_light`
- `dynamic_breathing_light`
- `speaker_with_light`
- `125db_speaker`
- `quad_speakers`
- `premium_speakers`
- `pc_level_wps_office`
- `split_screen`
- `keyboard_support`
- `mouse_support`
- `stylus_support`
- `vip_edition`
- `protective_cover`
- `tempered_film`
- `maps`
- `fitness_tracking`
- `health_monitoring`
- `sport_light`
- `led_power_display`
- `open_ear_design`

### Use Case Tags

- `budget_phone`
- `budget_tablet`
- `premium_phone`
- `flagship_rugged_phone`
- `midrange_phone`
- `entry_level`
- `value_for_money`
- `professional_use`
- `student_use`
- `remote_work`
- `office_work`
- `online_meetings`
- `document_editing`
- `presentations`
- `note_taking`
- `digital_textbooks`
- `homework`
- `research`
- `entertainment`
- `movies`
- `streaming`
- `reading`
- `casual_gaming`
- `outdoor`
- `camping`
- `hiking`
- `running`
- `swimming`
- `construction`
- `factory`
- `warehouse`
- `delivery_driver`
- `field_engineer`
- `security_work`
- `emergency_use`
- `travel`
- `commuting`
- `kids_learning`
- `family_use`
- `fitness`
- `sports`
- `music`
- `pool_training`

### Price Segment Tags

- `under_100`
- `under_150`
- `under_200`
- `under_300`
- `under_400`
- `under_500`
- `under_600`
- `over_600`
- `budget`
- `affordable`
- `mid_price`
- `premium`
- `discounted`
- `sale_price`
- `bundle_price`

### Color And Variant Tags

- `black`
- `gray`
- `blue`
- `green`
- `yellow`
- `orange`
- `red`
- `silver`
- `gold`
- `golden`
- `purple`
- `pink`
- `white`
- `khaki`
- `plain`
- `animal`
- `eu_plug`
- `us_plug`
- `uk_plug`
- `eu_version`
- `us_version`
- `global_version`
- `with_accessories`
- `with_headphones`
- `standard_version`
- `vip_edition_variant`

### Content Intent Tags

- `recommendation`
- `comparison`
- `spec_explanation`
- `buying_decision`
- `how_to_choose`
- `best_of`
- `top_pick`
- `product_update`
- `launch_news`
- `tech_insight`
- `faq_answer`
- `support_answer`
- `warranty_answer`
- `shipping_answer`
- `compatibility`
- `accessory_advice`
- `maintenance`
- `durability_explanation`
- `battery_explanation`
- `camera_explanation`
- `tablet_vs_laptop`
- `android_vs_ipad`
- `rugged_phone_guide`
- `headphones_guide`

## 12. Tagging Rules

Tags should come from three sources:

1. Direct extraction: product type, collection, product family, title, specs, price, color, OS, battery size, RAM, storage.
2. Inference rules: if battery is over 10,000mAh, add `large_battery`; if product belongs to rugged phone collection, add `rugged_phone`; if article discusses students, add `student_use`.
3. LLM-assisted tagging: use local Ollama model to suggest use-case and intent tags, then validate against the approved taxonomy.

No tag should be accepted if it is not in the taxonomy unless the scraper writes it to a review report first.

## 13. Scrape Validation

Each scraper run should produce a report:

- Number of product records found.
- Number of article records found.
- Number of page records found.
- Number of image URLs found.
- Number of products without images.
- Number of products without prices.
- Number of products without specs.
- Number of duplicate URLs.
- Number of failed pages.
- New products since last run.
- Removed or unavailable products since last run.
- Tags needing review.

## 14. Chatbot Guardrails

The chatbot should:

- Prefer official scraped Doogee content over model memory.
- Say when it does not have enough information.
- Avoid inventing specs, prices, or availability.
- Mention that prices and stock can change.
- Provide source links for important claims.
- Use structured product records for exact specs.
- Use blog/news content for advice and buying guides.
- Return product images from stored official image URLs or cached image records.

## 15. Development Phases

Phase 1: Planning

- Finalize blueprint.
- Finalize folder structure.
- Finalize scraper sources.
- Finalize tag taxonomy.
- Finalize data model.

Phase 2: Scraper MVP

- Scrape homepage, collections, product JSON, product pages, and blog Atom feed.
- Store raw and processed data.
- Create validation report.

Phase 3: Tagging And Cleaning

- Normalize products/articles/images.
- Apply deterministic tags.
- Use Ollama-assisted tag suggestions.
- Review missed/unknown tags.

Phase 4: Embeddings And Search

- Chunk content.
- Generate local embeddings.
- Store vector index.
- Add structured product filtering.

Phase 5: Chatbot MVP

- Build local chat API.
- Add retrieval pipeline.
- Add citations.
- Add product image lookup.
- Test common customer questions.

Phase 6: Demo UI

- Build clean web chat interface.
- Add product cards.
- Add image responses.
- Add comparison views.
- Add suggested queries.

Phase 7: Upgrade Path

- Add stronger hosted models as optional providers.
- Add scheduled scraper refresh.
- Add admin review dashboard for tags and missing data.
- Add multilingual support.
- Add analytics for unanswered questions.

## 16. Recommended Demo Story

The demo should show Doogee that this system can support marketing, sales, and customer service.

Suggested demo flow:

1. Ask for all rugged Android phones with large batteries.
2. Ask for a budget recommendation for outdoor workers.
3. Ask to compare two products.
4. Ask for product images.
5. Ask a blog-style education question like "Why choose a rugged phone?"
6. Ask a support question like warranty or shipping.
7. Show that every answer comes from official scraped content.

## 17. Immediate Next Decisions

Before coding starts, decide:

- Preferred local stack: Python backend, Node backend, or hybrid.
- Vector store choice: Chroma, LanceDB, FAISS, or SQLite-based option.
- UI direction: simple web app first, or API first.
- Whether product images should be cached locally or referenced by official CDN URL first.
- Which Ollama chat model and embedding model to use on the development machine.
- Whether scraper refresh should be manual only at first or scheduled later.

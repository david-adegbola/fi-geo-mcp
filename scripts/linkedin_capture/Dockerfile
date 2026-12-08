FROM mcr.microsoft.com/playwright:v1.56.0-noble

# The site names Inter and IBM Plex Mono in styles.css and loads no web fonts, so the
# image must have them installed or every capture falls back to generic Linux fonts.
RUN apt-get update \
    && apt-get install -y --no-install-recommends fonts-inter fonts-ibm-plex \
    && rm -rf /var/lib/apt/lists/* \
    && fc-cache -f \
    && fc-list : family | grep -qx "Inter" \
    && fc-list : family | grep -q "IBM Plex Mono"

WORKDIR /capture

COPY package.json ./
RUN npm install --omit=dev --no-audit --no-fund

COPY capture.mjs ./

ENV WORKSPACE_ROOT=/workspace \
    OUTPUT_DIR=/output

ENTRYPOINT ["node", "capture.mjs"]

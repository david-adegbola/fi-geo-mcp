FROM mcr.microsoft.com/playwright:v1.56.0-noble

WORKDIR /capture

COPY package.json ./
RUN npm install --omit=dev --no-audit --no-fund

COPY capture.mjs ./

ENV WORKSPACE_ROOT=/workspace \
    OUTPUT_DIR=/output

ENTRYPOINT ["node", "capture.mjs"]

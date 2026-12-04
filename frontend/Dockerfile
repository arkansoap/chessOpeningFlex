# Stage 1: Vite build. Stage 2: nginx serves the bundle and relays /api to the backend.
FROM node:22-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
# The postinstall step downloads the Stockfish WASM builds (scripts/fetch-stockfish.mjs).
COPY scripts ./scripts
RUN npm ci
COPY . .
RUN npm run build

FROM nginx:1.27-alpine
COPY --from=build /app/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY nginx-headers.conf /etc/nginx/app-headers.conf
EXPOSE 80

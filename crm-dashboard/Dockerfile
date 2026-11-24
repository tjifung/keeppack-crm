FROM node:24-slim AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --ignore-scripts --legacy-peer-deps
COPY . .
ARG NEXT_PUBLIC_API_URL=http://localhost:8026
ENV NEXT_PUBLIC_API_URL=$NEXT_PUBLIC_API_URL
ENV NEXT_PUBLIC_KEEPPACK_TEAM_MODE=true
ENV KEEPPACK_TEAM_MODE=true
ENV NEXT_TELEMETRY_DISABLED=1
RUN npm run build
FROM node:24-slim
WORKDIR /app
ENV NODE_ENV=production
ENV KEEPPACK_TEAM_MODE=true
ENV NEXT_TELEMETRY_DISABLED=1
COPY --from=build /app ./
RUN npm prune --omit=dev --ignore-scripts --legacy-peer-deps
EXPOSE 3026
CMD ["npm", "start", "--", "--hostname", "0.0.0.0", "--port", "3026"]

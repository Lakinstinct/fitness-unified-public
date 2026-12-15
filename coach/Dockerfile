# openGym's Coach module, unchanged, served by server.mjs (see PATCHES.md).
FROM node:22-alpine
WORKDIR /app
COPY package.json package-lock.json* ./
RUN npm install --omit=dev --silent
COPY . .
ENV COACH_PORT=8091
EXPOSE 8091
CMD ["node", "server.mjs"]

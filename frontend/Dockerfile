FROM node:24-bookworm-slim
WORKDIR /app
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ .
COPY bench/reports ./bench/reports
EXPOSE 5173
CMD ["npm", "run", "dev", "--", "--host", "0.0.0.0"]

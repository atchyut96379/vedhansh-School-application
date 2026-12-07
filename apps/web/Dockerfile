FROM node:22-slim
WORKDIR /app
COPY .next/standalone ./
COPY .next/static ./apps/web/.next/static
COPY public ./apps/web/public
ENV PORT=3000
EXPOSE 3000
CMD ["node", "apps/web/server.js"]

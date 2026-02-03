// src/server.ts
import Fastify from "fastify";
import { PrismaClient } from "@prisma/client";
import {
  create,
  insert,
  search,
  type AnyOrama,
} from "@orama/orama";
import { persist, restore } from "@orama/plugin-data-persistence";
// import OpenAI from "openai";

import 'dotenv/config'
import { OpenAIApi, Configuration } from "openai-edge";


const prisma = new PrismaClient();

// ---------- Embeddings helper (OpenAI) ----------
const config = new Configuration({
    apiKey: process.env.OPENAI_API_KEY,
});

const openai = new OpenAIApi(config);

export async function getEmbeddings(text: string) {
    try {
        const response = await openai.createEmbedding({
            model: "text-embedding-ada-002",
            input: text.replace(/\n/g, " "),
        });
        const result = await response.json();
        console.log(result)
        if (result.error) {
            console.log(result.error)
            throw new Error(result.error.message);
        }
        return result.data[0].embedding as number[];
    } catch (error) {
        // console.log("error calling openai embeddings api", error);
        throw error;
    }
}

// ---------- Orama Client ----------
class OramaClient {
  private orama!: AnyOrama;
  private accountId: string;

  constructor(accountId: string) {
    this.accountId = accountId;
  }

  private async saveIndex() {
    const index = await persist(this.orama, "json");
    console.log("Saving Orama index for account:", this.accountId);
    await prisma.account.update({
      where: { id: this.accountId },
      data: { oramaIndex: index as any }, // JSON column in your Prisma schema
    });
  }

  async initialize() {
    const account = await prisma.account.findUnique({
      where: { id: this.accountId },
    });

    if (!account) {
      throw new Error("Account not found");
    }

    if (account.oramaIndex) {
      // Restore existing index
      this.orama = await restore("json", account.oramaIndex as any);
    } else {
      // Create new index
      this.orama = await create({
        schema: {
          subject: "string",
          body: "string",
          rawBody: "string",
          fromEmailAddress: "string",
          to: "string[]",
          sentAt: "string",
          threadId: "string",
          embeddings: "vector[1536]", // must match embedding size
        },
      });
      await this.saveIndex();
    }
  }

  async textSearch(term: string) {
    return await search(this.orama, { term });
  }

  async insertDoc(document: any) {
    await insert(this.orama, document);
    await this.saveIndex();
  }

  async vectorSearch(term: string) {
    const embeddings = await getEmbeddings(term);
    console.log("\n\n\n\n");
    console.log("Performing vector search with embeddings:", embeddings.slice(0, 5), "...");
    console.log("\n\n\n\n");
    const results = await search(this.orama, {
      mode: "hybrid",
      term,
      vector: {
        value: embeddings,
        property: "embeddings",
      },
      similarity: 0.8,
      limit: 10,
    });
    return results;
  }
}

// ---------- In-memory cache of Orama instances ----------
const clients = new Map<string, OramaClient>();

async function getClient(accountId: string): Promise<OramaClient> {
  console.log("Getting Orama client for account:", accountId);
  let client = clients.get(accountId);
  if (!client) {
    client = new OramaClient(accountId);
    await client.initialize();
    clients.set(accountId, client);
  }
  return client;
}

// ---------- Fastify server + routes ----------
const fastify = Fastify({ logger: true });

interface SearchBody {
  accountId: string;
  term: string;
}

interface InsertBody {
  accountId: string;
  document: any;
}

fastify.post<{ Body: SearchBody }>("/search", async (request, reply) => {
  const { accountId, term } = request.body;
  const client = await getClient(accountId);
  const results = await client.textSearch(term);
  return reply.send(results);
});

fastify.post<{ Body: SearchBody }>("/vector-search", async (request, reply) => {
  const { accountId, term } = request.body;
  console.log("Received vector search request for account:", accountId, "term:", term);
  const client = await getClient(accountId);
  const results = await client.vectorSearch(term);
  return reply.send(results);
});

fastify.post<{ Body: InsertBody }>("/insert", async (request, reply) => {
  const { accountId, document } = request.body;
  const client = await getClient(accountId);
  await client.insertDoc(document);
  return reply.send({ ok: true });
});

// Simple health check
fastify.get("/health", async () => ({ status: "ok" }));

// ---------- Start server ----------
const PORT = Number(process.env.PORT) || 53477;

fastify
  .listen({ port: PORT, host: "0.0.0.0" })
  .then(() => {
    console.log(`Orama service listening on port ${PORT}`);
  })
  .catch((err) => {
    fastify.log.error(err);
    process.exit(1);
  });

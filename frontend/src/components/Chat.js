import "@chatscope/chat-ui-kit-styles/dist/default/styles.min.css";
import {
  MainContainer,
  ChatContainer,
  MessageList,
  Message,
  MessageInput,
} from "@chatscope/chat-ui-kit-react";
import { useState } from "react";
import axios from "axios";

const API_URL = process.env.REACT_APP_API_URL || "http://localhost:8000";

const Chat = () => {
  const [messages, setMessages] = useState([]);
  const [conversationId, setConversationId] = useState(null);

  const toApiMessages = (items) =>
    items.map((message) => ({
      role: message.sender === "user" ? "user" : "assistant",
      content: message.content,
    }));

  const handleSend = async (_innerHtml, _textContent, innerText) => {
    const text = innerText.trim();
    if (!text) return;

    const userMessage = {
      direction: "outgoing",
      content: text,
      sentTime: new Date(),
      sender: "user",
    };
    const nextMessages = [...messages, userMessage];
    setMessages(nextMessages);

    try {
      const response = await axios.post(`${API_URL}/chat`, {
        messages: toApiMessages(nextMessages),
        conversation_id: conversationId,
        debug: false,
        deep_thinking_mode: false,
        search_before_planning: false,
      });
      if (response.data?.conversation_id) {
        setConversationId(response.data.conversation_id);
      }

      const answer =
        response.data?.response ||
        response.data?.answer ||
        "응답이 없습니다.";

      setMessages((prev) => [
        ...prev,
        {
          direction: "incoming",
          content: answer,
          sentTime: new Date(),
          sender: "ai",
        },
      ]);
    } catch (error) {
      const detail = error.response?.data?.detail;
      const message = Array.isArray(detail)
        ? detail.map((item) => item.msg).join("\n")
        : detail || error.message || "서버와 통신 중 오류가 발생했습니다.";

      setMessages((prev) => [
        ...prev,
        {
          direction: "incoming",
          content: message,
          sentTime: new Date(),
          sender: "ai",
        },
      ]);
    }
  };

  return (
    <div style={{ position: "relative", height: "100vh" }}>
      <MainContainer>
        <ChatContainer>
          <MessageList>
            {messages.map((message, index) => (
              <Message
                key={index}
                style={{ padding: "1rem 0" }}
                model={{
                  direction: message.direction,
                  message: message.content,
                  sentTime: message.sentTime.toLocaleTimeString(),
                  sender: message.sender,
                  position: "single",
                }}
              />
            ))}
          </MessageList>
          <MessageInput
            placeholder="메시지를 입력하세요"
            attachButton={false}
            onSend={handleSend}
          />
        </ChatContainer>
      </MainContainer>
    </div>
  );
};

export default Chat;
